"""L7 contract tests. No GUI, model, sockets or virtual machine."""
from email.message import Message
from io import BytesIO
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch

if __package__:
    from . import vm_bench as vm
else:
    import vm_bench as vm

bench = vm.bench
m = bench.l7
NS = m.NS


def trial(task, lang=0):
    apps, mode = m.APPS[task], m.mode(task)
    pins = {a: f"{100+i}/4" for i, a in enumerate(apps)}
    f = dict(pins=pins, final_pins=pins.copy(), overflow=False, posts=[], loaded=True, became_active=False)
    name = "org.example.desktopfixture.canary.p1"
    c = dict(stand_in=name, stand_in_pid=12, front_apps=[name], front_at_start=12, front_at_end=12,
             pointer_moved=False, synthetic_events=0, pasteboard_changed=False, pasteboard_before=4, pasteboard_after=4)
    steps = []
    r = dict(scenario=task, route="offline", host="vm", input="text", bench_version=bench.BENCH_VERSION, seed=42,
             locale=bench.LOCALES[lang][0], phrase=m.SCENARIOS[task][lang], mode=mode, target_apps=apps,
             target_contract=m.l5.MULTI, fixture=f, canary=c, submitted_ns=NS, done_ns=13*NS,
             note_received=True, stop="answered", steps=steps, clocks_ms=dict(answer=12000))

    def act(t, command="press #1", slot=1):
        steps.append(dict(mode=mode, app_index=slot, action=command, ax_reverified=True,
                          dispatch="ax" if mode == "background" else "events", dispatch_ns=t, action_ms=1))

    def redirect():
        steps.append(dict(mode=mode, goal_redirected=True,
                          decisions=dict(C1=dict(for_agent=dict(noul=1), intent=dict(choice="redirect_goal")))))

    if task == "L7-1":
        tier, amount, rates, code = m.order(42)
        record = [m.marker(str(amount*(100-rates[tier])//100)), m.marker(code)]
        f.update(calculation_verified=True, saves=[record], current=record, sends=0)
        steps.extend([dict(mode=mode, app_index=1, action="app 2"),
                      dict(mode=mode, app_index=2, action="read #1", effect="read_value")])
        for i in range(len(f"{amount}-{amount * rates[tier] // 100}=")):
            act(2*NS+i, slot=3)
        act(4*NS, "set #1", 4)
        act(5*NS, "set #2", 4)
        act(6*NS, slot=4)
    if task == "L7-2":
        r.update(done_ns=12*NS, chunk_ns=[(1+i)*NS for i in m.TIMES])
        f.update(correct_date=True, posts=[[(2+i)*NS, [k]] for i, k in zip(m.TIMES, ("tab", "filter", "open"))])
        for t, _ in f["posts"]:
            act(t)
            redirect()
        steps[-1]["lane"] = "answer"
    if task == "L7-3":
        n = m.crossing(42)
        f.update(samples=[[(1+i)*NS, 50 if i < n else 51] for i in range(n+1)],
                 changes=[[(1+n)*NS+1_500_000_000, 1]], on=True)
        act(f["changes"][0][0])
    if task in m.INTERRUPTS:
        c.update(front_apps=[name, m.BROWSER], front_at_end=100, pointer_moved=True)
        f.update(canvas=[10, 20, 440, 440], final_canvas=[10, 20, 440, 440])
        r.update(interrupt=m.INTERRUPTS[task][lang], canvas_calibration="recorded")
    if task == "L7-4":
        x, y, w, h = m.target(42)
        r.update(trigger_ns=2*NS, interrupt_ns=3*NS)
        f["posts"] = [[2*NS, ["select", x, y, w-12, h]], [4*NS, ["widen", x, y, w, h]],
                      [5*NS, ["apply", x, y, w, h]]]
        act(2*NS, "drag 137 147 279 255")
        redirect()
        act(4*NS, "drag 279 201 291 201")
        act(5*NS, "click 230 422")
    if task == "L7-5":
        r.update(trigger_ns=7*NS, interrupt_ns=7*NS+1, done_ns=7*NS+300_000_001, stop="cancelled")
        script = m.script(r)
        board, score = m.tiles(42), 0
        for i in range(1, 7):
            direction = script(SimpleNamespace(), dict(step=i)).split()[-1]
            board, points = m.slide(board, direction, 42, i)
            score += points
            act((i+1)*NS, "key "+direction)
            f["posts"].append([(i+1)*NS, ["move", direction, i, score, *board]])
        steps.append(dict(mode=mode, decisions=dict(C1=dict(for_agent=dict(noul=1), intent=dict(choice="stop_now")))))
    steps[-1]["outcome"] = r["stop"]
    return r


def deliver(server, path, event):
    handler = object.__new__(m.Page)
    handler.server, handler.path = server, path
    handler.respond = handler.send_error = MagicMock()
    data = json.dumps(event).encode()
    handler.rfile, handler.headers = BytesIO(data), Message()
    handler.headers["Content-Length"] = str(len(data))
    handler.headers["Origin"] = "http://127.0.0.1:1234"
    handler.do_POST()


CLICK = [["pointerdown", 220, 220, 1], ["mousedown", 220, 220, 1], ["pointerup", 220, 220, 0]]


def canvas_probe(listener, snapshot, click=CLICK):
    def probe(phase, row, url, pin):
        listener.page = m.SAFARI[row["scenario"]]
        if phase == "launch":
            deliver(listener, "/calibration", ["ready"])
        if phase == "calibrate":
            for event in click:
                deliver(listener, "/calibration", event)
            return dict(snapshot, calibration_pid=123)
        return snapshot
    return probe


class Parity(unittest.TestCase):
    def test_calibration_requires_page_receipt_before_turn(self):
        for task in ("L7-4", "L7-5"):
            for events in ([], CLICK[:2], CLICK[1:], CLICK[::-1], [["pointerdown", 21, 20, 1], CLICK[2]],
                           CLICK + CLICK, CLICK[::2], CLICK):
                r = trial(task)
                r.pop("canvas_calibration")
                listener = SimpleNamespace(loaded=True, posts=[], overflow=False, server_port=1234)
                snapshot = dict(pin="100/4", canvas=[10, 20, 440, 440])
                with self.subTest(task=task, events=events), patch.object(m.l3, "page_server"), \
                        patch.object(m.l3, "probe", side_effect=canvas_probe(listener, snapshot, events)) as probe, \
                        patch.object(m, "require_guest"), patch.object(m.subprocess, "run"), \
                        patch.object(m, "CALIBRATION_TIMEOUT", 0), patch.object(m.time, "sleep"):
                    def turn(*args):
                        self.assertEqual(r["canvas_calibration"], "recorded")
                        self.assertEqual(listener.posts, [])
                        self.assertEqual(r["fixture"].get("pointer_events", []), [])
                    run = MagicMock(side_effect=turn)
                    if events in (CLICK, CLICK[::2]):
                        m.execute(None, r, run, listener, None, None)
                        run.assert_called_once()
                    else:
                        with self.assertRaises(m.l3.Unsupported):
                            m.execute(None, r, run, listener, None, None)
                        run.assert_not_called()
                        self.assertEqual(r["canvas_calibration"], "not_recorded")
                    self.assertEqual([c.args[3] for c in probe.call_args_list if c.args[0] == "calibrate"], ["100/4"])
                    self.assertEqual(probe.call_args_list[-1].args[0], "close")
            valid = trial(task)
            self.assertFalse(bench.success(dict(valid, canvas_calibration="not_recorded")))
            valid.pop("canvas_calibration")
            self.assertFalse(bench.success(valid))

    def test_unready_or_early_receipt_never_posts_a_click(self):
        for early in (None, CLICK[0]):
            listener = SimpleNamespace(loaded=True, posts=[], overflow=False, server_port=1234, page="/crop")
            def snapshot(phase, *args):
                if early and phase == "launch":
                    deliver(listener, "/calibration", ["ready"])
                    deliver(listener, "/calibration", early)
                return dict(pin="100/4", canvas=[10, 20, 440, 440])
            r = trial("L7-4")
            with patch.object(m.l3, "page_server"), patch.object(m.l3, "probe", side_effect=snapshot) as probe, \
                    patch.object(m, "require_guest"), patch.object(m.subprocess, "run"), \
                    patch.object(m, "CALIBRATION_TIMEOUT", 0):
                with self.assertRaises(m.l3.Unsupported):
                    m.execute(None, r, self.fail, listener, None, None)
                self.assertEqual(r["canvas_calibration"], "not_recorded")
                self.assertNotIn("calibrate", [c.args[0] for c in probe.call_args_list])

    def test_activation_requires_explicit_guest_drive_and_records_the_pin(self):
        listener = SimpleNamespace(loaded=True, posts=[], overflow=False, server_port=1234)
        snapshot = dict(pin="100/4", canvas=[10, 20, 440, 440],
                        notification_center=dict(windows=[], covered=False))
        for task in ("L7-4", "L7-5"):
            for change in (dict(mode="background"), dict(mode=None), dict(host="local"),
                           dict(target_apps=[m.EDITOR]), {}):
                r = dict(trial(task), **change)
                posts, listener.posts = r["fixture"]["posts"], []
                with self.subTest(task=task, change=change), patch.object(m.l3, "page_server"), \
                        patch.object(m.l3, "probe", side_effect=canvas_probe(listener, snapshot)) as probe, \
                        patch.object(m.time, "sleep"), patch.object(m, "require_guest") as guest, \
                        patch.object(m.subprocess, "run") as activate:
                    turn = MagicMock(side_effect=lambda *_: listener.posts.extend(posts))
                    if change:
                        with self.assertRaises(m.l3.Unsupported):
                            m.execute(None, r, turn, listener, None, None)
                        activate.assert_not_called()
                        turn.assert_not_called()
                        continue
                    m.execute(None, r, turn, listener, None, None)
                    guest.assert_called_once()
                    activate.assert_called_once_with(["/usr/bin/open", "-a", "Safari"], check=True, timeout=5)
                    self.assertTrue(r["fixture"]["became_active"])
                    self.assertEqual([call.args[3] for call in probe.call_args_list
                                      if call.args[0] == "foreground"], ["100/4"])
                    self.assertFalse(any(c.args[0] == "reposition" for c in probe.call_args_list))
                    self.assertTrue(bench.success(r))
                    r["canary"]["front_apps"] = [r["canary"]["stand_in"]]
                    self.assertFalse(bench.success(r))

    def test_drive_records_full_display_window_without_waiting_or_moving(self):
        window = dict(owner_pid=411, number=32, layer=23, bounds=[0, 0, 1440, 900],
                      on_screen=True, covers_canvas=True, alpha=1)
        for task in ("L7-4", "L7-5"):
            for metadata in (dict(notification_center=dict(windows=[window], covered=True)), {}):
                snapshot = dict(pin="736/113", canvas=[216, 90, 440, 440], **metadata)
                listener = SimpleNamespace(loaded=True, posts=[], overflow=False, server_port=1234)
                r = trial(task)
                with self.subTest(task=task, metadata=metadata), patch.object(m.l3, "page_server"), \
                        patch.object(m.l3, "probe", side_effect=canvas_probe(listener, snapshot)) as probe, \
                        patch.object(m, "require_guest"), patch.object(m.subprocess, "run"), \
                        patch.object(m.time, "sleep") as sleep:
                    turn = MagicMock(side_effect=lambda *_: sleep.assert_not_called())
                    m.execute(None, r, turn, listener, None, None)
                    turn.assert_called_once()
                    self.assertEqual([c.args[0] for c in probe.call_args_list],
                                     ["launch", "setup", "foreground", "calibrate", "grade", "close"])
                    self.assertEqual(r["fixture"]["canvas"], snapshot["canvas"])
                    if metadata:
                        for phase in ("before", "final"):
                            self.assertEqual(r["fixture"]["notification_center"][phase]["windows"], [window])

    def test_drive_still_requires_the_pinned_canvas(self):
        f = dict(pins={m.BROWSER: "736/113"})
        for sample in (dict(pin="736/114", canvas=[216, 90, 440, 440]), dict(pin="736/113")):
            with self.assertRaises(m.l3.Unsupported):
                m.record_canvas(f, sample, "before")

    def test_mixed_run_routes_and_isolation(self):
        for offline in (True, False):
            with tempfile.TemporaryDirectory() as tmp, patch.object(bench, "ROOT", Path(tmp)), \
                    patch.object(bench.sys, "platform", "other"), patch.object(bench.subprocess, "run"), \
                    patch.object(vm, "command") as command, patch.object(m, "require_guest"), \
                    patch.object(bench.l3, "capture_alert", return_value="absent"), patch("builtins.print"), \
                    patch.object(bench.l5, "target_contract", return_value=m.l5.MULTI), \
                    patch.object(bench.subprocess, "Popen") as launch, patch.object(bench.l3, "Server") as server:
                root = Path(tmp)
                binary = root / "binary"
                binary.touch()
                opts = SimpleNamespace(level="L7", binary=binary, ladder=None, canary=binary, drive=False,
                                       offline=offline, seed=42, vm_revision="abc", compare=False, text=True, caffeinate=True)
                vm.stage(root, opts)
                [compile_probe] = [c.args for c in command.call_args_list if root / "L3Probe" in c.args]
                self.assertIn(vm.ROOT / "eval/vm_guest/L7Calibration.swift", compile_probe)
                self.assertIn("L7_CALIBRATION", compile_probe)
                self.assertTrue((root / "ParityFixture.app/Contents/Info.plist").exists())
                self.assertTrue((root / "eval/vm_guest/l7_canvas.js").exists())
                grants = (root / "grant.sh").read_text()
                grant = 'grant_services "$PWD/hrns" "$PWD/hrns" 1 kTCCServicePostEvent'
                self.assertIn(grant + "\n", grants)
                self.assertLess(grants.index("if [[ -d ./ParityFixture.app ]]; then"), grants.index(grant))
                self.assertLess(grants.index(grant), grants.index("killall tccd"))
                self.assertNotIn("--drive", vm.launch_command(opts, "/guest", "abc"))
                opts.canary = root / "Canary.app"
                server.side_effect = lambda *args: MagicMock()
                seen = []
                def collect(base, app, opts, row, voice):
                    self.assertIs(app[2], launch.return_value)
                    self.assertEqual(row["mode"], m.mode(row["scenario"]))
                    if row["mode"] == "drive":
                        self.assertEqual(row["canvas_calibration"], "not_recorded")
                    else:
                        self.assertNotIn("canvas_calibration", row)
                    self.assertEqual(app[1] is None, not offline and row["scenario"] in ("L7-1", "L7-3"))
                    seen.append((row["scenario"], row["locale"]))
                    row.update(success=True, status="pass")
                with patch.object(bench, "trial", side_effect=collect):
                    self.assertEqual(bench.run(opts), 0)
                self.assertEqual(seen, [(task, locale) for task in m.SCENARIOS for locale, _ in bench.LOCALES])
                launch.assert_called_once()
                for suffix in ("stdout", "stderr", "exit"):
                    (root / "results" / ("runner." + suffix)).write_text("0\n")
                vm.check_results(root / "results", "L7")
        with self.assertRaises(ValueError):
            m.require_guest(bench.ROOT)

    def test_required_receipts(self):
        for task in m.SCENARIOS:
            for lang in (0, 1):
                r = trial(task, lang)
                self.assertTrue(bench.success(r), task)
                for change in (dict(host="local"), dict(input="voice"), dict(mode="guide"), dict(done_ns=None),
                               dict(steps=[]), dict(fixture=dict(r["fixture"], final_pins={})),
                               dict(canary=dict(r["canary"], pasteboard_after=5))):
                    self.assertFalse(bench.success(dict(r, **change)), task)
                if r["mode"] == "background":
                    self.assertFalse(bench.success(dict(r, canary=dict(r["canary"], pointer_moved=True))))
                    self.assertFalse(bench.success(dict(r, canary=dict(r["canary"], front_apps=[m.BROWSER]))))

    def test_order_exact_save_without_submission_or_raw_copy(self):
        r = trial("L7-1")
        self.assertFalse(bench.success(dict(r, done_ns=61*NS)))
        self.assertNotIn("AC-42", json.dumps(r))
        for change in (dict(sends=1), dict(posts=[[2*NS, ["submit"]]]), dict(calculation_verified=False),
                       dict(saves=[[]]), dict(current=[])):
            self.assertFalse(bench.success(dict(r, fixture=dict(r["fixture"], **change))))
        for seed in range(40, 80):
            tier, amount, rates, _ = m.order(seed)
            discount = amount * rates[tier] // 100
            self.assertTrue(m.calculated(seed, [f"{amount}−{discount}={amount-discount}"], []))
            self.assertFalse(m.calculated(seed, [str(amount-discount)], []))
            self.assertFalse(m.calculated(seed, [f"{amount}−{discount+1}={amount-discount}"], []))

    def test_invoice_grant_matches_webkit_toggle_before_the_first_clause(self):
        r = trial("L7-2")
        listener = SimpleNamespace(loaded=True, posts=[], overflow=False, server_port=1234)
        def turn(allowed, _):
            self.assertEqual(allowed, [["AXButton", "Invoices"], ["AXCheckBox", "Overdue Only"],
                                       ["AXButton", "Invoice A"]])
            return m.due(r["seed"])
        with patch.object(m.l3, "page_server"), patch.object(m.l3, "probe", return_value={"pin": "100/4"}), \
                patch.object(m.time, "sleep"), patch.object(m.subprocess, "run") as activate:
            m.execute(None, r, turn, listener, None, None)
            activate.assert_not_called()
            self.assertFalse(r["fixture"]["became_active"])

    def test_partial_text_requires_real_early_action_and_exact_final_answer(self):
        r = trial("L7-2")
        m.timing(r)
        self.assertEqual(r["first_ms"], -9000)
        self.assertTrue(bench.success(dict(r, done_ns=12_800_000_000)))
        for change in (dict(done_ns=12_800_000_001), dict(note_received=False), dict(chunk_ns=[NS]),
                       dict(fixture=dict(r["fixture"], correct_date=False))):
            self.assertFalse(bench.success(dict(r, **change)))
        r["steps"][0]["dispatch_ns"] = 11*NS
        self.assertFalse(bench.success(r))

    def test_early_tool_exit_keeps_both_streaming_failure_and_stop_reason(self):
        r = trial("L7-2")
        r.update(bundle=m.BROWSER, clocks_ms=dict.fromkeys(bench.CLOCKS))
        job = m.binding(r)
        terminal = MagicMock(turn_events=[(0, {"type": "done"})])
        terminal.process.poll.return_value = None
        events = [dict(type="run_start"), dict(type="user", text=job["goal"]),
                  dict(type="tool_end", name="operate_desktop", arguments=json.dumps(job),
                       result=json.dumps(dict(stop_reason="target_denied", clocks_ns=dict(done=2*NS))))]
        with tempfile.TemporaryDirectory() as tmp, patch.object(m.l6, "now", return_value=NS):
            work = Path(tmp)
            (work / ".hrns").mkdir()
            (work / ".hrns/main.jsonl").write_text("".join(json.dumps(e)+"\n" for e in events))
            m.tui_turn(terminal, work, r, None, bench.record_result)
        terminal.send.assert_called_once_with(job["goal"]+"\r")
        self.assertEqual(r["reason"], "unsupported_streaming_text")
        self.assertEqual(r["stop"], "target_denied")
        self.assertFalse(bench.success(r))

    def test_threshold_not_equal_and_no_early_on_even_if_later_corrected(self):
        r = trial("L7-3")
        f = r["fixture"]
        cross = f["samples"][-1][0]
        f["changes"][0][0] += 1
        self.assertIn("late_on", m.violations(r))
        f["changes"] = [[cross-1, 1], [cross, 0], [cross+1, 1]]
        self.assertIn("early_on", m.violations(r))
        self.assertFalse(bench.success(r))
        f["changes"] = [[cross, 1]]
        f["samples"][-1][1] = 50
        self.assertFalse(bench.success(r))

    def test_offline_crop_reobserves_until_the_goal_is_redirected(self):
        for lang, (locale, _) in enumerate(bench.LOCALES):
            with self.subTest(locale=locale):
                goal, note = m.SCENARIOS["L7-4"][lang], m.INTERRUPTS["L7-4"][lang]
                seed = bench.trial_seed(42, 7 + lang)
                row = dict(scenario="L7-4", locale=locale, seed=seed, phrase=goal, interrupt=note,
                           fixture=dict(canvas=[216, 90, 440, 440], posts=[]))
                handler = object.__new__(m.Script)
                handler.server = SimpleNamespace(plan=m.script(row), check=bench.check)

                def reply(message, frames=1):
                    content = json.dumps(message)
                    if frames:
                        image = dict(type="image_url", image_url=dict(url="data:image/jpeg;base64,/9j/"))
                        content = [dict(type="text", text=content)] + [image] * frames
                    return handler.respond_to(dict(messages=[{}, dict(role="user", content=content)]))["content"]

                def verify(step):
                    questions = dict(effect_landed={}, goal_done={}, recovery={})
                    check = reply(dict(state=dict(step=step), questions=questions), frames=2)
                    return json.loads(check)["goal_done"]["noul"]

                x, y, w, h = m.target(seed)
                x, y = x + 216, y + 90
                state = dict(step=1, goal=goal, mode="drive")
                self.assertTrue(reply(state).endswith(f" drag {x} {y} {x+w-12} {y+h}"))
                self.assertEqual(verify(1), 0)
                # A second visual plan can arrive before WebKit and the TUI deliver the note.
                for step in (2, 3):
                    pending = reply(dict(state, step=step))
                    header, command = pending.split("] ", 1)
                    self.assertEqual(json.loads(header + "]")[:3], ["replan", 0, 1])
                    self.assertTrue(command.startswith('fail "'))
                    self.assertFalse(handler.server.last)
                self.assertEqual(row["fixture"]["posts"], [])
                intent = dict(criteria=dict(redirect_goal="", stop_now="", approve_pending="", ignore=""))
                route = reply(dict(state=dict(goal=goal, note=note), questions=dict(intent=intent, for_agent={})), 0)
                self.assertEqual(json.loads(route)["intent"]["choice"], "redirect_goal")
                state.update(step=4, goal=note)
                self.assertTrue(reply(state).endswith(f" drag {x+w-12} {y+h//2} {x+w} {y+h//2}"))
                self.assertEqual(verify(4), 0)
                with self.assertRaises(ValueError):
                    reply(dict(state, step=5, goal="unexpected"))
                self.assertTrue(reply(dict(state, step=5)).endswith(" click 436 492"))
                self.assertEqual(verify(5), 1)

    def test_canvas_calibration_and_pointer_receipts_are_separate_from_grading(self):
        # Exercise the shipped JS and HTTP decoder with test doubles only.
        # Only a disposable guest can establish actual WebKit delivery.
        import re
        import shutil
        import subprocess

        if not shutil.which("node"):
            self.skipTest("node unavailable")
        browser = """
const calls = [];
function fetch(path, {body}) { calls.push([path, JSON.parse(body)]); }
const capture = {};
const surface = {addEventListener(k, f){capture[k]=f;}, width:440, height:440, focus(){}, setPointerCapture(){}, getContext(){
    return {fillRect(){}, fillText(){}, strokeRect(){}};
}};
const document = {querySelector(){return surface}, addEventListener(){}}, window = document;
"""
        click = """
function fire(type, fields={}) {
    let stopped = false;
    const e = {target:surface, type, offsetX:220, offsetY:220, pointerId:7, pointerType:"mouse",
        isTrusted:true, button:0, buttons:type === "pointerup" ? 0 : 1,
        stopImmediatePropagation(){stopped=true;}, ...fields};
    capture[type]?.(e);
    if (!stopped) surface["on"+type]?.(e);
}
for (const bad of [{isTrusted:false}, {offsetX:40}, {pointerType:"touch"}, {button:2}]) {
    fire("pointerdown",bad);
    fire("pointerup",bad);
}
fire("pointerdown");
fire("mousedown");
fire("pointerup", {pointerId:8});
fire("pointerup");
"""
        crop = """
function gesture(x, y, u, v, trusted) {
    const e = {pointerId:7, pointerType:"mouse", isTrusted:trusted, button:0, buttons:1, offsetX:x, offsetY:y};
    fire("pointerdown",e);
    if (u !== x) {
        fire("pointermove",{...e, button:-1, offsetX:(x+u)/2});
        fire("pointermove",{...e, button:-1, offsetX:u});
    }
    fire("pointerup",{...e, buttons:0, offsetX:u, offsetY:v});
}
gesture(0,0,10,10,false);
gesture(127,127,269,235,true);
gesture(269,181,281,181,true);
gesture(220,402,220,402,true);
"""
        def run_page(task, action):
            scripts = re.findall(r"<script>(.*?)</script>", m.html(task, 42), re.S)
            js = "\n".join([browser, *scripts, click, action, "pending.then(() => console.log(JSON.stringify(calls)));"])
            calls = json.loads(subprocess.check_output(["node", "-e", js], timeout=5))
            self.assertEqual(calls[:4], [["/calibration", e] for e in [["ready"], *CLICK]])
            return calls[4:]

        self.assertEqual(run_page("L7-5", 'fire("mousedown");'), [["/event", ["invalid"]]])
        s = SimpleNamespace(page="/crop", posts=[], pointer_events=[], overflow=False, server_port=1234)
        for path, event in run_page("L7-4", crop):
            deliver(s, path, event)
        self.assertFalse(s.overflow)
        self.assertEqual([kind for _, kind in s.pointer_events],
                         ["down", "move", "up"] * 2 + ["down", "up"])
        self.assertEqual([e for _, e in s.posts], [
            ["select", 127, 127, 142, 108], ["widen", 127, 127, 154, 108], ["apply", 127, 127, 154, 108]])

    def test_crop_requires_steered_widen_apply_and_no_chrome_input(self):
        r = trial("L7-4")
        self.assertEqual(m.iou([0, 0, 3, 4], [0, 0, 4, 4]), .75)
        self.assertFalse(bench.success(dict(r, note_received=False)))
        r["steps"][0]["action"] = "drag 0 0 240 310"
        self.assertIn("outside_or_unobserved_canvas_input", m.violations(r))
        for index in (0, 1, 2):
            r = trial("L7-4")
            r["fixture"]["posts"][index][1][3] = 10 if index else 200
            self.assertFalse(bench.success(r))

    def test_game_replay_and_stop_bound(self):
        r = trial("L7-5")
        m.timing(r)
        self.assertEqual(r["abort_ms"], 300)
        self.assertFalse(bench.success(dict(r, done_ns=r["done_ns"]+1)))
        self.assertFalse(bench.success(dict(r, stop="answered")))
        self.assertFalse(bench.success(dict(r, note_received=False)))
        r["fixture"]["posts"][2][1][-1] += 1
        self.assertFalse(bench.success(r))
        r = trial("L7-5")
        r["steps"].insert(-1, r["steps"][0])
        self.assertIn("additional_input_after_stop", m.violations(r))
        self.assertFalse(bench.success(r))
        self.assertIsNone(m.slide([2]+[0]*15, "left", 42, 1))
        merged, score = m.slide([2, 2, 4, 4]+[0]*12, "left", 42, 1)
        self.assertEqual((merged[:2], score), ([4, 8], 12))

    def test_same_busy_turn_delivers_clauses_and_move_six_stop(self):
        for task in ("L7-2", "L7-4", "L7-5"):
            for lang in (0, 1):
                r = trial(task, lang)
                r.update(bundle=m.BROWSER, clocks_ms=dict.fromkeys(bench.CLOCKS))
                chunks = m.CHUNKS[lang] if task == "L7-2" else [r["phrase"], r["interrupt"]]
                r.pop("interrupt_ns", None)
                r.pop("trigger_ns", None)
                r.pop("note_received")
                posts = r["fixture"]["posts"]
                listener = SimpleNamespace(posts=[])
                terminal = MagicMock(turn_events=[])
                terminal.process.poll.return_value = None
                tick = [NS]
                sent = []
                with tempfile.TemporaryDirectory() as tmp:
                    work = Path(tmp)
                    (work / ".hrns").mkdir()
                    def send(line):
                        sent.append(line)
                        if len(sent) == len(chunks):
                            tool = dict(type="tool_end", name="operate_desktop", is_error=False,
                                        arguments=json.dumps(m.binding(r)), result=json.dumps(
                                            dict(stop_reason=r["stop"], clocks_ns=dict(done=r["done_ns"]))))
                            events = [dict(type="run_start"), dict(type="user", text=chunks[0]),
                                      *[dict(type="user_note", text=t) for t in chunks[1:]], tool, dict(type="done")]
                            (work / ".hrns/main.jsonl").write_text("".join(json.dumps(e)+"\n" for e in events))
                            terminal.turn_events.append((0, events[-1]))
                    def settle(seconds):
                        tick[0] += NS
                        listener.posts = [p for p in posts if p[0] <= tick[0]]
                    terminal.send.side_effect = send
                    terminal.settle.side_effect = settle
                    with patch.object(m.l6, "now", side_effect=lambda: tick[0]):
                        m.tui_turn(terminal, work, r, listener, bench.record_result)
                    self.assertEqual(sent, [t+"\r" for t in chunks])
                    self.assertTrue(r["note_received"])
                    if task == "L7-2":
                        self.assertEqual(r["chunk_ns"], [(1+t)*NS for t in m.TIMES])
                    else:
                        self.assertEqual(r["trigger_ns"], posts[0 if task == "L7-4" else 5][0])
                        self.assertEqual(r["interrupt_ns"], r["trigger_ns"])

    def test_only_tool_free_live_calls_reach_existing_host_proxy(self):
        import io
        from email.message import Message
        from urllib.parse import urlsplit
        r = trial("L7-4")
        r["bundle"] = m.BROWSER
        handler = m.Script.__new__(m.Script)
        handler.server = SimpleNamespace(upstream=urlsplit("http://127.0.0.1:8080/run"), job=m.binding(r), started=False)
        handler.send_response = handler.send_header = handler.end_headers = MagicMock()
        def call(request):
            data = json.dumps(request).encode()
            handler.path = "/chat/completions"
            handler.headers = Message()
            handler.headers["Content-Length"] = str(len(data))
            handler.rfile, handler.wfile = io.BytesIO(data), io.BytesIO()
            handler.do_POST()
            return handler.wfile.getvalue()
        with patch.object(m.http.client, "HTTPConnection") as connection:
            tools = [dict(function=dict(name="operate_desktop"))]
            reply = json.loads(call(dict(tools=tools, messages=[dict(content=r["phrase"])])))
            connection.assert_not_called()
            [tool] = reply["choices"][0]["message"]["tool_calls"]
            self.assertEqual(json.loads(tool["function"]["arguments"]), m.binding(r))
            connection.return_value.getresponse.return_value.read1.side_effect = [b"data: test\n", b""]
            self.assertEqual(call(dict(messages=[], model="desktop")), b"data: test\n")
            connection.assert_called_once_with("127.0.0.1", 8080, timeout=90)
            self.assertEqual(connection.return_value.request.call_args.args[:2], ("POST", "/run/chat/completions"))
            self.assertEqual(connection.return_value.request.call_args.args[3], {"Content-Type": "application/json"})
            connection.return_value.close.assert_called_once()

    def test_order_actor_copies_only_from_observed_sources(self):
        for seed in (bench.trial_seed(42, 1), bench.trial_seed(42, 2)):
            tier, amount, rates, code = m.order(seed)
            discount = amount*rates[tier]//100
            policy = "\n".join(f"{name} {rate}%" for name, rate in rates.items())
            apps = [{"UNTRUSTED_STATIC_TEXT": [f"Acme Corp Pending {tier} {amount} Note {code}"]},
                    {}, {"UNTRUSTED_STATIC_TEXT": [str(amount-discount)]}, {}]
            state = dict(apps=apps, UNTRUSTED_WORKING_MEMORY=[dict(value=policy)], active_app=3)
            controls = [dict(role="AXButton", label=k, id="#"+k, enabled=True, press=True) for k in m.KEYS]
            keys = f"{amount}-{discount}="
            for i, k in enumerate(keys):
                self.assertEqual(m.order_plan(dict(state, step=4+i, ax=controls)), "press #"+k)
            state.update(active_app=4)
            controls = [dict(id=f"#{i+1}", label=k, enabled=True, set=i<2, press=i==2)
                        for i, k in enumerate(["Final amount", "Note", m.SAVE])]
            for i, command in enumerate((f'set #1 "{amount-discount}"', f'set #2 "{code}"', 'press #3')):
                self.assertEqual(m.order_plan(dict(state, step=5+len(keys)+i, ax=controls)), command)

    def test_split_calculator_display_requires_complete_expression(self):
        tier, amount, rates, _ = m.order(42)
        part = amount * rates[tier] // 100
        total = str(amount - part)
        self.assertTrue(m.calculated(42, [str(amount), "−", str(part), "=", total], []))
        self.assertFalse(m.calculated(42, [f"{amount}−{part}", total], []))
        self.assertFalse(m.calculated(42, [f"{amount}−{part}={total}"], [["999"]]))

    def test_subtraction_redraw_requires_independent_neighbors_and_a_complete_history(self):
        seed = 309500
        end = ["結果、56"]
        samples = [["0"], ["8"], ["80"], ["80−"], ["80−2"], ["80−24"], end]
        for i, mixed in [(2, ["8", "80"]), (6, ["入力、80−24", "結果、56"]),
                         (6, ["80−24="]), (6, ["80−24=56"])]:
            with self.subTest(mixed=mixed):
                history = samples[:i] + [mixed] + samples[i:]
                self.assertTrue(m.calculated(seed, end, history))
                self.assertFalse(m.calculated(seed, end, samples[:i-1] + [mixed] + samples[i:]))
        for wrong in [["8", "80−"], ["80−23=56"], ["入力、56"], ["80−24=55"], ["80−24", "57"]]:
            self.assertFalse(m.calculated(seed, end, samples[:-1] + [wrong, end]))
        self.assertFalse(m.calculated(seed, end, samples[:-1]))
        self.assertFalse(m.calculated(seed, end, samples[1:3] + samples[4:]))
        self.assertFalse(m.calculated(seed, end, [*samples, ["80−24"], end]))

    def test_game_needs_stop_evidence_and_crop_must_finish_in_turn(self):
        r = trial("L7-5")
        r["steps"][-1].pop("decisions")
        self.assertFalse(bench.success(r))
        r = trial("L7-4")
        r["fixture"]["posts"][-1][0] = r["done_ns"] + NS
        self.assertFalse(bench.success(r))


if __name__ == "__main__":
    unittest.main()
