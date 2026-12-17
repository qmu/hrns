"""Receipt and scoring checks. No speech, desktop or model requests."""
import json
from pathlib import Path
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

if __package__:
    from . import desktop_bench as bench
else:
    import desktop_bench as bench


class DesktopBenchmark(unittest.TestCase):
    @patch.object(bench.sys, "platform", "darwin")
    @patch.object(bench.subprocess, "run")
    def test_only_drive_requires_unlocked_screen(self, run):
        run.return_value.returncode = 0
        run.return_value.stdout = b"<key>CGSSessionScreenIsLocked</key>\n <true/>"
        self.assertEqual(bench.unavailable(True), "screen is locked")
        with patch.object(bench.ctypes, "CDLL") as lib:
            lib.return_value.CGPreflightPostEventAccess.return_value = False
            self.assertIsNone(bench.unavailable())
            lib.return_value.CGPreflightPostEventAccess.assert_not_called()
        run.return_value.returncode = 1
        self.assertIn("unavailable", bench.unavailable(True))

    @patch.object(bench, "speech", return_value=(None, 0))
    @patch.object(bench.subprocess, "Popen", side_effect=RuntimeError("stop before launch"))
    def test_trial_grants_drive_only_with_flag(self, launch, speech):
        with tempfile.TemporaryDirectory() as tmp:
            config = Path(tmp) / "original.json"
            config.write_text('{"desktop_allow_drive":true,"model":"example"}')
            for offline, drive in [(False, False), (True, False), (False, True), (True, True)]:
                base = Path(tmp) / f"{offline}-{drive}"
                base.mkdir()
                opts = SimpleNamespace(offline=offline, config=config, drive=drive)
                row = dict(scenario="scroll", phrase="Scroll down", locale="en-US")
                with self.assertRaisesRegex(RuntimeError, "stop before launch"):
                    bench.trial(base, ("fixture", "app"), opts, row, None)
                trial = json.loads((base / "config.json").read_text())
                self.assertIs(trial["desktop_allow_drive"], drive)
                self.assertIs("--activate" in launch.call_args.args[0], drive)
                self.assertEqual(trial["model"], "fixture" if offline else "example")
                self.assertIs(json.loads(config.read_text())["desktop_allow_drive"], True)

    def test_fast_path_needs_a_matching_fixture_and_no_model_calls(self):
        row = dict(mode="background", scenario="exact-label click", fixture=dict(success=True, became_active=False), stop="answered",
                   decision_calls=0, chat_decider_calls=0, actor_calls=0, frames_sent=0,
                   steps=[dict(mode="background", ax_reverified=True, lane="exact", dispatch="ax", action_ms=100)])
        self.assertTrue(bench.success(row))
        for change in [dict(fixture=dict(success=False)), dict(chat_decider_calls=1),
                       dict(fixture=dict(success=True, became_active=True)),
                       dict(steps=[dict(row["steps"][0], dispatch="events")]),
                       dict(steps=[dict(row["steps"][0], dispatch=None)]),
                       dict(steps=[dict(row["steps"][0], mode="drive")]),
                       dict(steps=[]), dict(steps=row["steps"] * 2), dict(stop="cancelled")]:
            self.assertFalse(bench.success(dict(row, **change)))

    @patch.object(bench.sys, "platform", "darwin")
    @patch.object(bench.subprocess, "Popen")
    @patch.object(bench, "run")
    def test_caffeinate_lifetime_and_default_mode(self, run, launch):
        with patch.object(bench.sys, "argv", ["bench", "--offline", "--caffeinate"]):
            bench.main()
        self.assertFalse(run.call_args.args[0].drive)
        launch.assert_called_once_with(["/usr/bin/caffeinate", "-d", "-i", "-w", str(bench.os.getpid())])
        launch.return_value.terminate.assert_called_once()
        launch.return_value.wait.assert_called_once()

    def test_target_glide_and_input_clocks_are_distinct(self):
        row = dict(submitted_ns=1000000, clocks_ms=dict.fromkeys(bench.CLOCKS))
        result = dict(clocks_ns=dict(feedback=4000000, pointer=604000000, action=720000000))
        bench.record_result(row, None, result)
        self.assertEqual([row[k + "_ms"] for k in ("feedback", "pointer", "action")], [3, 603, 719])

    @patch.object(bench, "await_file")
    @patch.object(bench, "speech", return_value=(None, 0))
    @patch.object(bench.subprocess, "Popen")
    @patch.object(bench, "Terminal")
    def test_voice_timeout_captures_pending_step_before_terminal_cleanup(self, terminal, *_):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            journal = base / "work/.hrns/desktop-use/run/steps.jsonl"
            def stall(*_):
                journal.parent.mkdir(parents=True)
                journal.write_text('{"step":1,"outcome":"in_progress","pending_call":"actor"}\n')
                raise TimeoutError("private exception")
            terminal.return_value.close.side_effect = journal.unlink
            opts = SimpleNamespace(offline=True, binary="unused", drive=False)
            row = dict(scenario="search", phrase="search", locale="en-US")
            with patch.object(bench, "collect", side_effect=stall):
                bench.trial(base, ("fixture", "app"), opts, row, None)
            self.assertFalse(journal.exists())
            self.assertEqual(row["status"], "fail")
            self.assertEqual(row["steps"][0]["pending_call"], "actor")
            self.assertNotIn("private exception", row["reason"])

    def test_timeout_keeps_partial_journal_and_renders_call_times(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            journal = work / ".hrns/desktop-use/run/steps.jsonl"
            journal.parent.mkdir(parents=True)
            steps = [dict(step=1, outcome="continue"),
                     dict(step=2, outcome="in_progress", pending_call="actor",
                          model_calls=dict(A=dict(ttfb_ms=20, total_ms=35)))]
            journal.write_text("".join(json.dumps(step) + "\n" for step in steps) + '{"step":')
            row = dict(scenario="search", locale="ja-JP", clocks_ms=dict.fromkeys(bench.CLOCKS),
                       decision_calls=None, actor_calls=None, frames_sent=None)
            bench.record_timeout(row, work)
            self.assertEqual(row["steps"], steps)
            self.assertFalse(row["success"])
            self.assertIsNone(row["actor_calls"])
            meta = dict.fromkeys(("mode", "bench_version", "route", "date", "revision", "hardware", "system", "models", "sha256"), "test")
            (work / "conditions.json").write_text(json.dumps(meta))
            (work / "run-01.json").write_text(json.dumps(row))
            report = bench.render(work, False)
            self.assertIn("step 1 continue", report)
            self.assertIn("A ttfb_ms=20 total_ms=35 pending actor", report)

    def test_answer_timing_and_failed_trials_are_rendered_from_raw_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            meta = dict(mode="background", route="offline", bench_version=2, date="test", revision="test", hardware="test",
                        system="test", models="fixture", sha256="test")
            (directory / "conditions.json").write_text(json.dumps(meta))
            row = dict(scenario="answer", locale="ja-JP", status="fail", submitted_ns=1000000,
                       clocks_ms=dict.fromkeys(bench.CLOCKS), fixture=dict(success=False))
            result = dict(stop_reason="answered", answer="wrong", actor_calls=1, frames_sent=1,
                          clocks_ns=dict(answer=5400000, done=6200000))
            self.assertEqual(bench.record_result(row, directory, result), "wrong")
            self.assertFalse(bench.success(row))
            (directory / "run-01.json").write_text(json.dumps(row))
            report = bench.render(directory, True)
            self.assertIn("| 4.4 | 5.2 | 0 | 1 | 1 | fail |", report)
            self.assertIn("v2 · background · offline", report)
            self.assertIn("OpenSkydive", report)
            self.assertIn("Freefall stub", report)
            self.assertIn("live Gemini", report)


if __name__ == "__main__":
    unittest.main()
