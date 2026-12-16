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
    def test_lock_and_unknown_state_stop_before_launch(self, run):
        run.return_value.returncode = 0
        run.return_value.stdout = b"<key>CGSSessionScreenIsLocked</key>\n <true/>"
        self.assertEqual(bench.unavailable(), "screen is locked")
        run.return_value.returncode = 1
        self.assertIn("unavailable", bench.unavailable())

    @patch.object(bench, "speech", return_value=(None, 0))
    @patch.object(bench.subprocess, "Popen", side_effect=RuntimeError("stop before launch"))
    def test_trial_grants_drive_in_both_copies_only(self, launch, speech):
        with tempfile.TemporaryDirectory() as tmp:
            config = Path(tmp) / "original.json"
            config.write_text('{"desktop_allow_drive":false,"model":"example"}')
            for offline in (False, True):
                base = Path(tmp) / str(offline)
                base.mkdir()
                opts = SimpleNamespace(offline=offline, config=config)
                row = dict(scenario="scroll", phrase="Scroll down", locale="en-US")
                with self.assertRaisesRegex(RuntimeError, "stop before launch"):
                    bench.trial(base, ("fixture", "app"), opts, row, None)
                trial = json.loads((base / "config.json").read_text())
                self.assertIs(trial["desktop_allow_drive"], True)
                self.assertEqual(trial["model"], "fixture" if offline else "example")
                self.assertIs(json.loads(config.read_text())["desktop_allow_drive"], False)

    def test_fast_path_needs_a_matching_fixture_and_no_model_calls(self):
        row = dict(scenario="exact-label click", fixture=dict(success=True), stop="answered",
                   decision_calls=0, chat_decider_calls=0, actor_calls=0, frames_sent=0,
                   steps=[dict(ax_reverified=True, lane="exact")])
        self.assertTrue(bench.success(row))
        for change in [dict(fixture=dict(success=False)), dict(chat_decider_calls=1),
                       dict(steps=[]), dict(steps=row["steps"] * 2), dict(stop="cancelled")]:
            self.assertFalse(bench.success(dict(row, **change)))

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
            opts = SimpleNamespace(offline=True, binary="unused")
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
            meta = dict.fromkeys(("mode", "date", "revision", "hardware", "system", "models", "sha256"), "test")
            (work / "conditions.json").write_text(json.dumps(meta))
            (work / "run-01.json").write_text(json.dumps(row))
            report = bench.render(work, False)
            self.assertIn("step 1 continue", report)
            self.assertIn("A ttfb_ms=20 total_ms=35 pending actor", report)

    def test_answer_timing_and_failed_trials_are_rendered_from_raw_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            meta = dict(mode="offline", date="test", revision="test", hardware="test",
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
            self.assertIn("OpenSkydive", report)
            self.assertIn("Freefall stub", report)
            self.assertIn("live Gemini", report)


if __name__ == "__main__":
    unittest.main()
