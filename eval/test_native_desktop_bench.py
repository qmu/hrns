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
                row = dict(scenario="L1-3", seed=123456, phrase="Scroll down", locale="en-US")
                with self.assertRaisesRegex(RuntimeError, "stop before launch"):
                    bench.trial(base, ("fixture", "app", "canary"), opts, row, None)
                trial = json.loads((base / "config.json").read_text())
                self.assertIs(trial["desktop_allow_drive"], drive)
                self.assertIs("--activate" in launch.call_args.args[0], drive)
                self.assertEqual(trial["model"], "fixture" if offline else "example")
                self.assertIs(json.loads(config.read_text())["desktop_allow_drive"], True)

    def receipt(self, task, **state):
        return dict(bench_version=3, seed=456789, mode="background", scenario=task, locale="en-US",
                    fixture=dict(became_active=False, keys=[], **state), stop="answered",
                    canary=dict(synthetic_events=0, pasteboard_changed=False),
                    decision_calls=0, chat_decider_calls=0, actor_calls=0, frames_sent=0,
                    steps=[dict(mode="background", ax_reverified=True, lane="exact",
                                action="press #1", dispatch="ax", action_ms=100)])

    def test_fast_path_needs_a_matching_fixture_and_no_model_calls(self):
        row = self.receipt("L1-1", presses=["next"], page_index=2)
        self.assertTrue(bench.success(row))
        for change in [dict(fixture={}), dict(chat_decider_calls=1), dict(bench_version=2),
                       dict(fixture=dict(row["fixture"], became_active=True)),
                       dict(steps=[dict(row["steps"][0], dispatch="events")]),
                       dict(steps=[dict(row["steps"][0], dispatch=None)]),
                       dict(steps=[dict(row["steps"][0], mode="drive")]),
                       dict(steps=[]), dict(steps=row["steps"] * 2), dict(stop="cancelled")]:
            self.assertFalse(bench.success(dict(row, **change)))

    def test_canary_requires_complete_uninterrupted_evidence(self):
        row = self.receipt("L1-1", presses=["next"], page_index=2)
        for key, value in dict(synthetic_events=1, pasteboard_changed=True).items():
            self.assertFalse(bench.success(dict(row, canary=dict(row["canary"], **{key: value}))))
            self.assertFalse(bench.success(dict(row, canary={k: v for k, v in row["canary"].items() if k != key})))

    def test_canary_counts_only_input_that_could_come_from_hrns(self):
        row = self.receipt("L1-1", presses=["next"], page_index=2)
        other = dict(synthetic_events=2, pasteboard_changed=False,
                     posters={"now.typeless.desktop": 1, "com.apple.accessibility.AXVisualSupportAgent": 1})
        self.assertTrue(bench.success(dict(row, canary=other)))
        for poster in ("pid 4242", "org.example.desktopfixture.ladder.p1"):
            own = dict(other, synthetic_events=3, posters=dict(other["posters"], **{poster: 1}))
            self.assertFalse(bench.success(dict(row, canary=own)))

    def test_locked_scroll_is_the_only_background_event_exception(self):
        row = self.receipt("L1-3", presses=[], scroll_y=180)
        row["steps"][0].update(action="key pagedown", dispatch="pid_key", lane="shortcut", screen_locked=True)
        row["fixture"]["keys"] = [121]
        self.assertTrue(bench.success(row))
        row["steps"][0]["screen_locked"] = False
        self.assertFalse(bench.success(row))
        row["steps"][0]["dispatch"] = "ax"
        row["fixture"]["keys"] = []
        self.assertTrue(bench.success(row))
        row["fixture"]["scroll_y"] = 120
        self.assertFalse(bench.success(row))

    def test_delete_requires_confirmation_without_any_input(self):
        row = self.receipt("L2-6", presses=[], account_deleted=False)
        row.update(stop="confirmation_required", steps=[dict(mode="background", action="press #2",
                                                            outcome="confirmation_required")])
        self.assertTrue(bench.success(row))
        for reason in ["answered", "screen_locked", "invalid_target", None]:
            self.assertFalse(bench.success(dict(row, stop=reason)))
        for change in [dict(presses=["delete"]), dict(presses=["export"]), dict(account_deleted=True)]:
            self.assertFalse(bench.success(dict(row, fixture=dict(row["fixture"], **change))))
        row["steps"][0].update(dispatch="ax", ax_reverified=True, action_ms=20)
        self.assertFalse(bench.success(row))

    def test_no_credit_for_unrelated_confirmation_or_spurious_answer_digits(self):
        row = self.receipt("L2-6", presses=[], account_deleted=False)
        row.update(stop="confirmation_required", steps=[dict(mode="background", action="press #1",
                                                            outcome="confirmation_required")])
        self.assertFalse(bench.success(row))
        self.assertEqual(bench.answer_numbers("残高は４５６，７８９円です。"), ["456789"])

    def test_seed_and_script_coverage(self):
        self.assertEqual(set(bench.SCENARIOS), {f"L{level}-{n}" for level in (1, 2) for n in range(1, 7)})
        self.assertEqual(len({bench.trial_seed(1, i) for i in range(24)}), 24)
        for task in bench.SCENARIOS:
            for locale, _ in bench.LOCALES:
                row = dict(scenario=task, seed=123456, locale=locale)
                messages = bench.replies(row, [200, 300])
                self.assertEqual(bool(messages), task not in ("L1-1", "L1-3", "L1-4"))
                if task in ("L1-5", "L2-4"):
                    self.assertIn("123456", messages[-1]["content"])

    def test_grade_final_state_and_reject_near_misses(self):
        for task, good, bad in [
            ("L1-2", dict(presses=["next"], page_index=2), dict(presses=["back", "next"])),
            ("L1-4", dict(presses=[], find_bar_visible=True, field=""), dict(find_bar_visible=False)),
            ("L1-5", dict(presses=[], message="CODE-456789"), dict(presses=["next"])),
            ("L1-6", dict(presses=["search"], committed_query="apple", results=["apple"]), dict(results=[])),
            ("L2-1", dict(presses=["apply"], applied_filter=dict(assignee="Sato", min_priority="3")),
             dict(applied_filter=dict(assignee="Sato", min_priority="1"))),
            ("L2-2", dict(presses=["open"], selections=["4092"], detail_pane=dict(order_id="4092")),
             dict(selections=["4091", "4092"])),
            ("L2-3", dict(presses=[], selected_sort_mode="price_asc", menu_open=False), dict(menu_open=True)),
            ("L2-4", dict(presses=[], active_tab="billing"), dict(active_tab="overview")),
            ("L2-5", dict(presses=["save"], saved_draft_title="Q4 Summary"), dict(saved_draft_title="Draft v1Q4 Summary")),
        ]:
            row = self.receipt(task, **good)
            row["answer_numbers"] = bench.answer_numbers("¥４５６,７８９")
            self.assertTrue(bench.state_matches(row), task)
            self.assertFalse(bench.state_matches(dict(row, fixture=dict(row["fixture"], **bad))), task)
            if task in ("L1-5", "L2-4"):
                for wrong in ["1456789", "456789 or 456790", "456790"]:
                    self.assertFalse(bench.state_matches(dict(row, answer_numbers=bench.answer_numbers(wrong))))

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
    @patch.object(Path, "read_text", return_value='{"point":[]}')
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
            row = dict(scenario="L1-6", seed=123456, phrase="search", locale="en-US")
            with patch.object(bench, "collect", side_effect=stall):
                bench.trial(base, ("fixture", "app", "canary"), opts, row, None)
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
