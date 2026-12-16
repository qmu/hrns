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
