#!/usr/bin/env python3
"""One pass through macOS Speech, Full TUI, desktop policy and a fresh AppKit app."""
import argparse
import array
import ctypes
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import platform
import plistlib
import subprocess
import sys
import tempfile
import time
import wave

if __package__:
    from .native_tui.driver import Terminal
else:
    from native_tui.driver import Terminal

ROOT = Path(__file__).resolve().parents[1]
SCENARIOS = {
    "search": ("Search for apple using the search button", "検索欄にアップルを英語で入力して検索ボタンを押して"),
    "answer": ("What is the code on the screen", "画面のコードは何"),
    "scroll": ("Scroll down", "下にスクロールして"),
    "find": ("Open the find bar", "検索バーを開いて"),
    "click": ("Click the button that advances to the following page", "次のページに進むボタンを押して"),
    "exact-label click": ("Press Next", "次へを押して"),
}
LOCALES = [("en-US", "Samantha"), ("ja-JP", "Kyoko")]
CLOCKS = ["transcript_final", "feedback", "pointer", "action", "answer", "done"]


def screen_status():
    if sys.platform != "darwin":
        return "macOS required"
    # Same lock check as the native probes. A failed read cannot establish an unlocked GUI.
    result = subprocess.run(["/usr/sbin/ioreg", "-n", "Root", "-d1", "-a"], capture_output=True)
    if result.returncode or not result.stdout:
        return "screen lock state unavailable (ioreg)"
    if b"<key>CGSSessionScreenIsLocked</key><true/>" in b"".join(result.stdout.split()):
        return "screen is locked"
    return None


def unavailable():
    reason = screen_status()
    if reason:
        return reason
    for framework, symbol, name in [
        ("ApplicationServices", "AXIsProcessTrusted", "Accessibility"),
        ("CoreGraphics", "CGPreflightScreenCaptureAccess", "Screen Recording"),
        ("CoreGraphics", "CGPreflightListenEventAccess", "Input Monitoring"),
        ("CoreGraphics", "CGPreflightPostEventAccess", "Event posting"),
    ]:
        lib = ctypes.CDLL(f"/System/Library/Frameworks/{framework}.framework/{framework}")
        check = getattr(lib, symbol)
        check.restype = ctypes.c_bool
        if not check():
            return name + " permission required"
    return None


def speech(directory, voice, text):
    src, dst = directory / "say.wav", directory / "speech.wav"
    subprocess.run(["/usr/bin/say", "-v", voice, "-o", src, "--file-format=WAVE",
                    "--data-format=LEI16@16000", text], timeout=20, check=True, capture_output=True)
    with wave.open(str(src), "rb") as audio:
        if (audio.getnchannels(), audio.getsampwidth(), audio.getframerate()) != (1, 2, 16000):
            raise ValueError("unexpected audio format")
        pcm = array.array("h", audio.readframes(audio.getnframes()))
    # Keep through the last voiced 20 ms block. At t=0 Speech has the entire clip.
    end = max(min(i + 320, len(pcm)) for i in range(0, len(pcm), 320)
              if max(map(abs, pcm[i:i+320])) >= 256)
    with wave.open(str(dst), "wb") as audio:
        audio.setparams((1, 2, 16000, 0, "NONE", "NONE"))
        audio.writeframes(pcm[:end].tobytes())
    return dst, end / 16


def replies(scenario):
    # The app exposes the field, search and next as the first three AX children.
    # Make the actor propose the click so its own safety batch runs after the ring.
    def actor(line):
        return dict(role="assistant", content=line)

    def step(line, done):
        gate = dict(goal_done=dict(noul=0), plan_stale=dict(noul=0),
                    risk_level=dict(confidence=1, score=0, probabilities=[1, 0, 0]))
        pick = dict(choice="ask_actor", confidence=1, probabilities=dict(ask_actor=1))
        effect = dict(goal_done=dict(noul=int(done)), effect_landed=dict(noul=1),
                      recovery=dict(choice="continue"))
        return [dict(answers=dict(gate, pick_action=pick)), actor(line),
                dict(answers=gate), dict(answers=effect)]
    if scenario == "search":
        return step('set #1 "apple"', False) + step("press #2", True)
    if scenario == "click":
        return step("press #3", True)
    if scenario == "answer":
        return [actor('done "Orchid 724"')]
    return []


def build_app(base):
    contents = base / "Fixture.app/Contents"
    exe = contents / "MacOS/Fixture"
    exe.parent.mkdir(parents=True)
    bundle = "org.example.desktopfixture.bench.p" + str(os.getpid())
    (contents / "Info.plist").write_bytes(plistlib.dumps(dict(
        CFBundleName="Fixture", CFBundleExecutable="Fixture", CFBundlePackageType="APPL",
        CFBundleIdentifier=bundle)))
    subprocess.run(["swiftc", ROOT / "eval/fixtures/desktop/Fixture.swift", "-o", exe],
                   check=True, timeout=180)
    return exe, bundle


def await_file(path, app):
    deadline = time.monotonic() + 10
    while not path.exists():
        if app.poll() is not None or time.monotonic() >= deadline:
            raise TimeoutError("fixture " + path.name)
        time.sleep(.02)


def collect(terminal, work, row):
    deadline = time.monotonic() + 90
    journal = work / ".hrns/main.jsonl"
    result = None
    while time.monotonic() < deadline:
        terminal.settle(.05)
        if terminal.process.poll() is not None:
            raise RuntimeError("terminal exited")
        screen = terminal.screen()
        for reason in ("Speech Recognition permission required", "On-device Speech Recognition unavailable"):
            if reason in screen:
                row.update(status="skip", reason=reason)
                return ""
        if "音声入力を停止しました" in screen:
            raise RuntimeError("recognition failed")
        if not journal.exists():
            continue
        data = journal.read_bytes()
        for line in data.split(b"\n")[:-1]:
            event = json.loads(line)
            kind = event.get("type")
            if kind == "user":
                row["transcript"] = event["text"]
            if kind == "desktop_voice_start" and event.get("times"):
                start, final = event["times"]
                row["submitted_ns"] = start
                row["clocks_ms"]["transcript_final"] = round((final - start) / 1e6, 3)
            if kind == "desktop_voice_result":
                result = json.loads(event["result"])
            if kind == "done":
                if not result or "submitted_ns" not in row:
                    raise RuntimeError("missing desktop or speech receipt")
                return record_result(row, work, result)
    raise TimeoutError("voice turn")


def record_result(row, work, result):
    for name, stamp in result.get("clocks_ns", {}).items():
        if stamp is not None and name in CLOCKS:
            row["clocks_ms"][name] = round((stamp - row["submitted_ns"]) / 1e6, 3)
    for name in ("feedback", "pointer", "action"):
        row[name + "_ms"] = row["clocks_ms"][name]
    row.update(stop=result.get("stop_reason"), decision_calls=result.get("decision_calls", 0),
               chat_decider_calls=result.get("chat_decider_calls", 0), actor_calls=result.get("actor_calls"),
               frames_sent=result.get("frames_sent"), decider=result.get("decider"))
    if result.get("log_path"):
        steps = (work / result["log_path"]).read_text().splitlines()
        row["steps"] = [json.loads(line) for line in steps]
    if result.get("status") == "unavailable" and "permission" in str(row["stop"]):
        row.update(status="skip", reason=row["stop"])
    return result.get("answer") or ""


def trial(base, app_info, opts, row, voice):
    exe, bundle = app_info
    scenario = row["scenario"]
    wav, row["speech_ms"] = speech(base, voice, row["phrase"])
    work = base / "work"
    work.mkdir()
    fixture = None
    if opts.offline:
        config = dict(model="fixture", desktop_allow_drive=True, elastic={
            "decision": {"models": {"clef-2": "cloudflare"}, "max_calls": 12}})
        fixture = base / "fixture.json"
        fixture.write_text(json.dumps(replies(scenario)))
    else:
        config = json.loads(opts.config.read_text())
    config.update(voice_locale=row["locale"], voice_mode="push-to-talk", voice_target_app=bundle)
    config_path = base / "config.json"
    config_path.touch(mode=0o600)
    config_path.write_text(json.dumps(config))
    app = subprocess.Popen([exe, "--bench", base, scenario, row["locale"]])
    try:
        await_file(base / "ready", app)
        terminal = Terminal(work, fixture, ["--config", config_path, "--voice-file", wav],
                            binary=opts.binary, access="full", extensions="+desktop_use",
                            home=None if opts.offline else Path.home(),
                            path="" if opts.offline else os.environ.get("PATH", ""),
                            extra_env={"HRNS_NO_UPDATE_CHECK": "1"})
        try:
            answer = collect(terminal, work, row)
        finally:
            terminal.close()
        if row["status"] == "skip":
            return
        (base / "answer").write_text(answer)
        (base / "answer").rename(base / "check")
        state = base / "state.json"
        await_file(state, app)
        row["fixture"] = json.loads(state.read_text())
        row["success"] = success(row)
        row["status"] = "pass" if row["success"] else "fail"
        if not row["success"] and row.get("stop") == "answered":
            row["reason"] = "fixture or operation mismatch"
    finally:
        if app.poll() is None:
            app.terminate()
        app.wait(timeout=10)


def success(row):
    if not row["fixture"]["success"] or row["stop"] != "answered":
        return False
    actions = [s for s in row.get("steps", []) if s.get("ax_reverified")]
    scenario = row["scenario"]
    if scenario == "answer":
        return not actions and row["clocks_ms"]["answer"] is not None
    if scenario == "search":
        return [s["action"].split()[0] for s in actions] == ["set", "press"]
    if len(actions) != 1:
        return False
    if scenario == "click":
        return "risk_level" in actions[0]["decisions"].get("A", {})
    lane = "exact" if scenario == "exact-label click" else "shortcut"
    return actions[0].get("lane") == lane and all(row[key] == 0 for key in
        ("decision_calls", "chat_decider_calls", "actor_calls", "frames_sent"))


def render(directory, compare):
    meta = json.loads((directory / "conditions.json").read_text())
    rows = [json.loads(path.read_text()) for path in sorted(directory.glob("run-*.json"))]
    lines = [f"# hrns desktop voice · {meta['mode']} · {meta['date']}", "",
             f"{meta['hardware']} · {meta['system']} · {meta['revision']} (working tree build)",
             f"Binary SHA-256 `{meta['sha256']}`", "",
             "One cold trial per language and scenario, including skips and failures. "
             "All clocks are milliseconds from submitting the endpoint-trimmed WAV to on-device Speech. "
             "The last voiced 20 ms block has peak amplitude ≥256 in 16-bit PCM. "
             "File recognition processes the complete utterance after that point. "
             "There is no live microphone, streaming overlap or silence detector.",
             "", "Feedback marks the first target ring and label, pointer the completed glide, "
             "and answer the written reply. These are AppKit draw acknowledgements. "
             "Physical refresh and audible speech are unmeasured. Action marks the first "
             "successful AX dispatch or posted input (including the initial click for a drive edit). "
             "Done is the desktop loop return. Decisions include chat batches. "
             "Frames count images supplied to model calls. A dash means no measurement.",
             "", meta["models"], "",
             "| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |",
             "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|"]
    for row in rows:
        clocks = row["clocks_ms"]
        decisions = row["decision_calls"]
        if decisions is not None:
            decisions += row["chat_decider_calls"]
        fields = [row["scenario"], row["locale"], *(clocks[k] for k in CLOCKS),
                  decisions, row["actor_calls"], row["frames_sent"], row["status"]]
        lines.append("| " + " | ".join("—" if v is None else str(v) for v in fields) + " |")
    for reason in sorted({row.get("reason") or row.get("stop") or "fixture mismatch"
                          for row in rows if row["status"] != "pass"}):
        lines.extend(["", f"- {reason}"])
    if compare:
        lines += ["", "## Published comparisons", "",
                  "Different clocks, workloads and hardware prevent a speed ranking. "
                  "hrns shows individual English / Japanese trials. Freefall shows quiet-screen "
                  "after-change medians over 30 simulated trials on M1 Pro, Darwin 25.6.0. "
                  "Its stubs use 300 ms STT, 1200 ms planner, 400 ms safety, ±15% jitter "
                  "and a 20 ms simulated client acknowledgement. Its non-browser find uses the planner.",
                  "", "| Scenario | hrns ms | Published ms | Endpoint and conditions |",
                  "|---|---:|---:|---|"]
        for scenario, reference in zip(SCENARIOS, [2058, 2120, 878, 2088, 2454, "0.14–0.40"]):
            clock = "answer" if scenario == "answer" else "action"
            values = [str(r["clocks_ms"][clock]) if r["clocks_ms"][clock] is not None else "—"
                      for r in rows if r["scenario"] == scenario]
            note = "Freefall stub · speech end to " + clock
            if scenario == "exact-label click":
                note = ("OpenSkydive · M4 Pro · six exact matches, no planner, 10 repeats each. "
                        "Text + controls ready to virtual dispatch, correct medians only")
            lines.append(f"| {scenario} | {' / '.join(values)} | {reference} | {note} |")
            if scenario == "scroll":
                lines.append(f"| scroll | {' / '.join(values)} | 266 | Opensky · M3 Max · warm local Whisper, "
                             "no model, last voiced block to changed offscreen pixels |")
        lines.extend(["| changing screen | — | 1310 / 1160 | Opensky · M3 Max · live Gemini 4 / 3.8 API, "
                      "4 trials each, clip end to action ready on simulated desktop |", "",
                      "Sources supplied with the brief: Freefall BENCHMARKS (Quiet screen, after), "
                      "OpenSkydive routing study (Music player and Practice note), Opensky latency."])
    report = "\n".join(lines) + "\n"
    (directory / "README.md").write_text(report)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--offline", action="store_true")
    mode.add_argument("--live", action="store_true")
    parser.add_argument("--config", type=Path, help="parent JSON config for live models")
    parser.add_argument("--compare", action="store_true")
    parser.add_argument("--binary", type=Path, default=Path(os.getenv("HRNS_DESKTOP_BIN", ROOT / "target/release/hrns")))
    opts = parser.parse_args()
    if opts.live and not opts.config:
        parser.error("--live needs --config")
    opts.binary = opts.binary.resolve()
    now = datetime.now().astimezone()
    evidence = ROOT / "eval/evidence" / now.strftime("desktop-bench-%Y%m%d-%H%M%S-%f")
    evidence.mkdir(parents=True, exist_ok=False)
    hardware = platform.machine()
    if sys.platform == "darwin":
        chip = subprocess.run(["/usr/sbin/sysctl", "-n", "machdep.cpu.brand_string"],
                              capture_output=True, text=True)
        hardware = chip.stdout.strip() or hardware
    meta = dict(date=now.isoformat(), mode="offline" if opts.offline else "live",
                hardware=hardware, system=platform.platform(),
                revision=subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
                sha256=hashlib.sha256(opts.binary.read_bytes()).hexdigest() if opts.binary.exists() else None,
                models="Offline fixture replies, 0 ms injected delay for both actor and decider. "
                       "Real macOS Speech and AppKit when available. No model quality claim."
                       if opts.offline else "Live configured models, no injected delay.")
    (evidence / "conditions.json").write_text(json.dumps(meta, indent=2) + "\n")
    failed = False
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        app = None
        error = None
        reason = unavailable()
        if not reason:
            try:
                app = build_app(base)
            except (OSError, subprocess.SubprocessError) as exc:
                error = "fixture build failed " + type(exc).__name__
        index = 0
        for scenario, phrases in SCENARIOS.items():
            for (locale, voice), phrase in zip(LOCALES, phrases):
                index += 1
                row = dict(scenario=scenario, locale=locale, voice=voice, phrase=phrase,
                           clocks_ms=dict.fromkeys(CLOCKS), feedback_ms=None, pointer_ms=None, action_ms=None,
                           decision_calls=None, actor_calls=None,
                           frames_sent=None, success=None, status="skip")
                skip = reason or screen_status()
                if skip:
                    row["reason"] = skip
                elif error:
                    row.update(reason=error, status="fail", success=False)
                else:
                    row.update(status="fail", success=False)
                    try:
                        with tempfile.TemporaryDirectory(dir=base) as run:
                            trial(Path(run), app, opts, row, voice)
                    except Exception as exc:
                        # Never copy terminal text, config, provider exceptions or paths into evidence.
                        row["reason"] = type(exc).__name__
                        if isinstance(exc, subprocess.CalledProcessError):
                            row["reason"] += " " + Path(exc.cmd[0]).name + " exit " + str(exc.returncode)
                        if isinstance(exc, TimeoutError):
                            row["reason"] += " during voice or fixture wait"
                if row["status"] == "skip":
                    row["success"] = None
                failed |= row["status"] == "fail"
                path = evidence / f"run-{index:02d}.json"
                path.write_text(json.dumps(row, indent=2, ensure_ascii=False) + "\n")
                report = render(evidence, opts.compare)
    print(evidence)
    print(report)
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
