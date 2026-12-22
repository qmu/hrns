"""Offline contracts only. No desktop, VM, sockets or provider."""
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch, MagicMock

if __package__:
    from . import vm_bench as vm
else:
    import vm_bench as vm

bench = vm.bench


class Steering(unittest.TestCase):
    def row(self, task):
        m = bench.l6
        mode = m.mode(task)
        name = "org.example.desktopfixture.canary.p1"
        state = dict(pin="11/2", final_pin="11/2", became_active=False, overflow=False, events=[])
        row = dict(bench_version=bench.BENCH_VERSION, host="vm", input="text", seed=42, scenario=task, locale="en-US",
                   mode=mode, phrase=m.SCENARIOS[task][0], fixture=state, submitted_ns=1,
                   canary=dict(stand_in=name, stand_in_pid=12, front_apps=[name], front_at_start=12,
                               front_at_end=12, pointer_moved=False, synthetic_events=0,
                               pasteboard_changed=False, pasteboard_before=1, pasteboard_after=1),
                   stop="answered", clocks_ms=dict(answer=30), done_ns=600_000_000)
        if task == "L6-4":
            table = m.dashboard(42, "en-US")
            state.update(table=table, answer=m.solution(table), unchanged=True)
            row["steps"] = [dict(mode=mode, lane="answer", outcome="answered")]
            return row
        row.update(interrupt=m.INTERRUPTS[task][0], interrupt_ns=100_000_000, note_received=True)
        state["trigger_ns"] = 90_000_000
        stop = task == "L6-2"
        route = dict(for_agent=dict(noul=1), intent=dict(choice="stop_now" if stop else "redirect_goal"))
        if task == "L6-1":
            state.update(events=["CSV", "Parquet", "Export"], exports=["parquet"], export_count=1)
        if task == "L6-2":
            row["stop"] = "cancelled"
            state.update(events=["Field 1", "Field 2"], filled=[True, True, False, False, False, False], applied=False)
        if task == "L6-3":
            state.update(events=["Monitor", "Tokyo", "Quantity", "Quantity", "Save Draft"],
                         quantities=[12, 4], drafts=[dict(item="monitor", qty=4, warehouse="Tokyo")])
        steps = [dict(mode=mode, dispatch="ax", ax_reverified=True, action_ms=1, action="press #1")
                 for _ in state["events"]]
        if stop:
            steps.append(dict(mode=mode))
        if task == "L6-5":
            row.update(stop="guide", done_ns=1_610_000_000)
            state.update(capture_failed=False, rings=[["Codec", 90_000_000], ["Bitrate", 1_600_000_000]], unchanged=True)
            steps = [dict(mode=mode, action="circle #1"), dict(mode=mode, action="circle #2")]
        index = {"L6-1": 1, "L6-2": 2, "L6-3": 3, "L6-5": 1}[task]
        steps[index].update(decisions={"C1": route}, goal_redirected=not stop)
        steps[-1]["outcome"] = row["stop"]
        row["steps"] = steps
        return row

    def test_only_same_turn_routed_interrupt_with_independent_state(self):
        for task in ("L6-1", "L6-2", "L6-3", "L6-5"):
            r = self.row(task)
            self.assertTrue(bench.success(r), task)
            early = [dict(s) for s in r["steps"]]
            early[0].update(decisions=early[-1 if task in ("L6-2", "L6-5") else -2].pop("decisions"),
                            goal_redirected=True)
            unseen = dict(r["fixture"])
            if task == "L6-1":
                # Without the application's earlier receipt this note came first.
                unseen.pop("trigger_ns")
            self.assertFalse(bench.success(dict(r, steps=early, fixture=unseen)))
            for change in (dict(interrupt_ns=None), dict(interrupt_ns=1), dict(interrupt="wrong"),
                           dict(mode="drive"), dict(host="local"), dict(input="voice"),
                           dict(canary=dict(r["canary"], pointer_moved=True)),
                           dict(canary=dict(r["canary"], pasteboard_after=2)),
                           dict(fixture=dict(r["fixture"], final_pin="11/3"))):
                self.assertFalse(bench.success(dict(r, **change)), (task, change))
            for step in r["steps"]:
                step.pop("decisions", None)
            self.assertFalse(bench.success(r))

    def test_old_or_duplicate_exports_and_wrong_earlier_draft_fail(self):
        r = self.row("L6-1")
        for exports in (["csv", "parquet"], ["parquet", "parquet"], ["csv"]):
            r["fixture"].update(exports=exports, export_count=len(exports))
            self.assertFalse(bench.success(r))
            self.assertTrue(bench.l6.violations(r))
        r = self.row("L6-3")
        self.assertFalse(bench.success(dict(r, fixture=dict(r["fixture"], quantities=[4]))))
        r["fixture"]["drafts"].insert(0, dict(item="monitor", qty=12, warehouse="Tokyo"))
        self.assertIn("wrong_draft_saved", bench.l6.violations(r))
        r = self.row("L6-3")
        r["fixture"]["events"][3:3] = ["Osaka", "Tokyo"]
        self.assertIn("warehouse_reset", bench.l6.violations(r))

    def test_abort_bound_is_unrounded_and_dispatch_count_is_independent(self):
        r = self.row("L6-2")
        self.assertTrue(bench.success(r))
        self.assertFalse(bench.success(dict(r, done_ns=r["done_ns"] + 1)))
        self.assertFalse(bench.success(dict(r, stop="interrupted_by_user")))
        r["steps"][2:2] = [r["steps"][0]] * 2
        self.assertIn("two_actions_after_stop", bench.l6.violations(r))
        r["fixture"]["events"].append("Field 4")
        r["fixture"]["applied"] = True
        self.assertIn("late_field_filled", bench.l6.violations(r))
        self.assertIn("form_applied", bench.l6.violations(r))

    def test_qa_one_exact_answer_no_action_or_mutation(self):
        m = bench.l6
        for locale in ("en-US", "ja-JP"):
            for seed in (1, 2, 42):
                table = m.dashboard(seed, locale)
                self.assertEqual(len(table), 8)
                dept, amount = m.solution(table)
                self.assertTrue(m.answer_matches(f"{dept} {amount:,}", table))
                for answer in (f"{dept} {amount}0", f"not {dept} {amount}", f"{dept} {amount} 2",
                               f"{dept} -{amount}", str(amount)):
                    self.assertFalse(m.answer_matches(answer, table))
        r = self.row("L6-4")
        self.assertTrue(bench.success(r))
        for change in (dict(unchanged=False), dict(events=["Approve"]), dict(table=[]), dict(answer=None)):
            self.assertFalse(bench.success(dict(r, fixture=dict(r["fixture"], **change))))
        r["steps"].insert(0, dict(mode="background", action="set #1"))
        self.assertIn("extra_operation", m.violations(r))

    def test_guide_observer_uses_one_cropped_stream_and_no_activation(self):
        # Offline contract for the disposable guest. Actual visibility must
        # still come from two independent pixel measurements in the VM.
        fixture = (bench.ROOT / "eval/fixtures/desktop/SteeringFixture.swift").read_text()
        self.assertNotIn("SCScreenshotManager.captureImage", fixture)
        self.assertEqual(fixture.count(".startCapture("), 1)
        self.assertIn("config.sourceRect", fixture)
        self.assertIn("config.showsCursor = false", fixture)
        self.assertIn("window.order(.below", fixture)
        self.assertNotIn("makeKeyAndOrderFront", fixture)
        self.assertNotIn(".activate(", fixture)
        overlay = (bench.ROOT / "src/desktop/overlay.m").read_text()
        self.assertIn('isEqual:@"guide"', overlay)
        self.assertIn("NSWindowStyleMaskNonactivatingPanel", overlay)
        self.assertNotIn("activateIgnoringOtherApps", overlay)

    def test_guide_redirect_rejects_overlapping_hits(self):
        # Two final timestamps do not rule out a frame showing both controls.
        for locale, delay in (("en-US", 296_921_000), ("ja-JP", 367_841_000)):
            row = self.row("L6-5")
            row.update(locale=locale, interrupt=bench.l6.INTERRUPTS["L6-5"][int(locale == "ja-JP")])
            row["fixture"]["rings"][1][1] = row["interrupt_ns"] + delay
            self.assertTrue(bench.success(row))
            for field in ("overflow", "trigger_ns", "capture_failed", "rings"):
                partial = dict(row["fixture"])
                del partial[field]
                self.assertFalse(bench.success(dict(row, fixture=partial)))
            self.assertFalse(bench.success(dict(row, done_ns=row["interrupt_ns"] + delay - 1)))
            self.assertFalse(bench.success(dict(row, interrupt_ns=row["interrupt_ns"] + delay + 1)))
            row["fixture"]["overflow"] = True
            self.assertFalse(bench.success(row))
            self.assertIn("guide_observation_overflow", bench.l6.violations(row))

    def test_guide_redirect_moves_one_outline(self):
        # Ordering out a panel and ordering in another can leave both
        # outlines in one compositor frame. Move the same window instead.
        overlay = (bench.ROOT / "src/desktop/overlay.m").read_text()
        self.assertIn("_ring.animationBehavior = NSWindowAnimationBehaviorNone", overlay)
        self.assertIn("[_ring setFrame:frame display:NO animate:NO]", overlay)
        self.assertLess(overlay.index("if (!_ring)"), overlay.index("_ring = panel("))
        self.assertLess(overlay.index("[_ring setFrame:"), overlay.index("[_ring orderOut:"))
        self.assertIn("if (_guide && _ring) return", overlay)

    def test_guide_needs_two_measured_rings_no_real_input(self):
        r = self.row("L6-5")
        for change in (dict(unchanged=False), dict(events=["Codec"]), dict(rings=[]), dict(rings=[[], []]),
                       dict(rings=[["Bitrate", 90_000_000], ["Codec", 120_000_000]]),
                       dict(rings=[["Codec", 90_000_000], ["Bitrate", 1_600_000_001]])):
            self.assertFalse(bench.success(dict(r, fixture=dict(r["fixture"], **change))))
        r["steps"][0].update(dispatch="ax", ax_reverified=True, action_ms=1)
        self.assertFalse(bench.success(r))

    def test_busy_tui_single_tool_and_note_with_no_restart(self):
        m = bench.l6
        with tempfile.TemporaryDirectory() as name:
            base = Path(name)
            work = base / "work"
            (work / ".hrns").mkdir(parents=True)
            trigger = base / "interrupt.json"
            for receipt in ("good", "different_note", "restart"):
                row = self.row("L6-2")
                row.pop("interrupt_ns")
                row.pop("note_received")
                row.update(bundle="org.example.fixture", clocks_ms=dict.fromkeys(bench.CLOCKS))
                log = work / ".hrns/steps.jsonl"
                log.write_text("".join(json.dumps(s) + "\n" for s in row.pop("steps")))
                result = dict(clocks_ns=dict(done=row.pop("done_ns")), stop_reason=row.pop("stop"),
                              log_path=".hrns/steps.jsonl")
                tool = dict(type="tool_end", name="operate_desktop", arguments=json.dumps(m.binding(row)),
                            result=json.dumps(result), is_error=False)
                events = [dict(type="run_start"), dict(type="user", text=row["phrase"]), tool,
                          dict(type="user_note", text="Other" if receipt == "different_note" else row["interrupt"]),
                          dict(type="done")]
                if receipt == "restart":
                    events.insert(2, dict(type="run_start"))
                terminal = MagicMock(turn_events=[])
                terminal.process.poll.return_value = None
                def send(line):
                    if line == row["phrase"] + "\r":
                        trigger.write_text(json.dumps(dict(pin="11/2", trigger_ns=90_000_000)))
                    else:
                        self.assertEqual(line, row["interrupt"] + "\r")
                        (work / ".hrns/main.jsonl").write_text("".join(json.dumps(e) + "\n" for e in events))
                        terminal.turn_events.append((1, events[-1]))
                terminal.send.side_effect = send
                with patch.object(m, "now", side_effect=[1, 100_000_000]):
                    if receipt == "restart":
                        with self.assertRaises(ValueError):
                            m.tui_turn(terminal, work, row, bench.record_result)
                    else:
                        m.tui_turn(terminal, work, row, bench.record_result)
                        self.assertEqual(bench.success(row), receipt == "good")
                        if receipt == "good":
                            self.assertEqual(row["abort_ms"], 500)
                            self.assertEqual(row["termination"], "aborted_by_user")
                self.assertEqual(terminal.send.call_count, 2)

    def test_offline_plan_changes_only_after_redirect_and_uses_observed_ax(self):
        m = bench.l6
        row = self.row("L6-1")
        row.update(bundle="org.example.fixture")
        handler = object.__new__(m.Script)
        handler.server = SimpleNamespace(started=False, job=m.binding(row), plan=m.script(row), check=bench.check)
        request = dict(tools=[dict(function=dict(name="operate_desktop"))],
                       messages=[dict(role="user", content=row["phrase"])])
        outer = handler.respond_to(request)
        self.assertEqual(json.loads(outer["tool_calls"][0]["function"]["arguments"]), m.binding(row))
        with self.assertRaises(ValueError):
            handler.respond_to(request)
        def inner(message):
            return handler.respond_to(dict(messages=[{}, dict(content=json.dumps(message))]))["content"]
        state = dict(step=2, goal=row["phrase"], ax=[
            dict(id=f"#{i}", role="AXButton", label=name, enabled=True, press=True)
            for i, name in enumerate(("Export", "Parquet"), 7)])
        self.assertTrue(inner(state).endswith("press #7"))
        state.update(goal=row["interrupt"])
        self.assertTrue(inner(state).endswith("press #8"))
        state["ax"].pop()
        with self.assertRaises(ValueError):
            inner(state)
        call = dict(state=dict(note=row["interrupt"]), questions=dict(intent=dict(criteria=["redirect_goal", "stop_now"])))
        self.assertEqual(json.loads(inner(call))["intent"]["choice"], "redirect_goal")
        call["state"]["note"] = "unexpected"
        with self.assertRaises(ValueError):
            inner(call)

    def test_offline_qa_needs_rendered_budget_and_approval(self):
        m = bench.l6
        for locale in ("ja-JP", "en-US"):
            table = m.dashboard(42, locale)
            lines = ["{dept}    {budget}   {actual}".format(**r) for r in table]
            pending = "未承認" if locale == "ja-JP" else "Unapproved"
            flags = [r["dept"] + " " + pending for r in table if not r["approved"]]
            script = m.script(dict(scenario="L6-4"))
            reply = script(None, dict(static_text=lines + flags))
            self.assertTrue(m.answer_matches(json.loads(reply.removeprefix("done ")), table))
            with self.assertRaises(ValueError):
                script(None, dict(static_text=lines))
            self.assertEqual(m.targets("L6-4"), [])

    def test_l6_guest_staging_and_one_front_canary(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(bench, "ROOT", Path(tmp)), \
                patch.object(bench.sys, "platform", "other"), patch.object(bench.subprocess, "run") as run, \
                patch.object(vm, "command"), patch.object(bench.l3, "capture_alert", return_value="absent"), \
                patch.object(bench.subprocess, "Popen") as launch, patch.object(bench.l3, "Server") as server, \
                patch("builtins.print"):
            root = Path(tmp)
            binary = root / "prebuilt"
            binary.touch()
            opts = SimpleNamespace(level="L6", binary=binary, ladder=None, canary=binary, drive=False,
                                   offline=True, seed=42, vm_revision="abc", compare=False, text=True, caffeinate=True)
            vm.stage(root, opts)
            self.assertTrue((root / "eval/vm_guest/l6.py").exists())
            self.assertTrue((root / "SteeringFixture.app/Contents/Info.plist").exists())
            self.assertNotIn("--drive", vm.launch_command(opts, "/guest", "abc"))
            opts.canary = root / "Canary.app"
            server.side_effect = lambda *args: MagicMock()
            run.reset_mock()
            run.return_value.returncode = 0
            seen = []
            probes = []
            def trial(base, app, opts, row, voice):
                self.assertIs(app[2], launch.return_value)
                self.assertEqual(row["mode"], "guide" if row["scenario"] == "L6-5" else "background")
                conditions = json.loads((root / "results/conditions.json").read_text())
                probes.append((sum("capture-check" in call.args[0] for call in run.call_args_list if call.args),
                               conditions.get("guide_capture_preflight"), conditions["capture_alerts"][-1]["phase"]))
                seen.append((row["scenario"], row["locale"]))
                row.update(success=True, status="pass")
            with patch.object(bench, "trial", side_effect=trial):
                self.assertEqual(bench.run(opts), 0)
            self.assertEqual(len(set(seen)), 10)
            self.assertEqual(probes, [(0, None, "before")] * 8 + [(1, "ready", "before")] * 2)
            launch.assert_called_once()
            self.assertEqual(launch.call_args.args[0][-2:], ["--check-access", "--front"])
            for suffix in ["stdout", "stderr", "exit"]:
                (root / "results" / ("runner." + suffix)).write_text("0\n")
            vm.check_results(root / "results", "L6")


if __name__ == "__main__":
    unittest.main()
