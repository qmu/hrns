"""Reaction probe: application receipt minus its own monotonic draw timestamp."""
import json
import math
from pathlib import Path
import plistlib
import random
import subprocess
import tempfile
import time

from . import baseline_cua as baseline

ROOT = Path(__file__).resolve().parents[2]
VARIANTS = {
    "ax": "Wait for the display to say READY, then click the named target immediately.",
    "visual": "Wait for the grey panel to show a bright target, then click it immediately.",
}


def grade(state):
    change, receipt = (state.get(key) for key in ("t_change_ns", "t_receipt_ns"))
    if receipt is None:
        return "miss", None
    target = state.get("target")
    clicked = state.get("clicked")
    if (type(change) is not int or type(receipt) is not int or change <= 0 or receipt < change
            or type(target) is not int or type(clicked) is not int or target != clicked):
        return "early_or_wrong_click", None
    return "pass", (receipt - change) / 1e6


def percentile(rows, fraction):
    values = sorted(math.inf if r["reaction_ms"] is None else r["reaction_ms"] for r in rows)
    return values[math.ceil(fraction * len(values)) - 1] if values else math.inf


def plan(seed):
    rng = random.Random(seed)
    for variant, phrase in VARIANTS.items():
        for index in range(1, 11):
            trial_seed = rng.randrange(1 << 32)
            trial = random.Random(trial_seed)
            yield dict(scenario=f"R1-{variant}-{index:02}", variant=variant, locale="en-US",
                       seed=trial_seed, phrase=phrase, target=trial.randrange(3 if variant == "ax" else 4),
                       hold_seconds=trial.uniform(2.5, 6.5))


def offline(app, base, variant, target):
    # Only the scripted driver uses the target coordinate or AX button name.
    desktop = baseline.Desktop(app.pid)
    (base / "start").touch()
    deadline = time.monotonic() + 9
    while time.monotonic() < deadline:
        if json.loads((base / "state.json").read_text()).get("t_change_ns"):
            break
        time.sleep(.01)
    else:
        raise TimeoutError("reaction fixture did not change")
    if variant == "visual":
        point = json.loads((base / "ready").read_text())["point"]
        desktop.invoke("left_click", {"coordinate": point}, 2)
    else:
        desktop.invoke("ax_press", {"text": ("Alpha", "Beta", "Gamma")[target]}, 2)
    while time.monotonic() < deadline and app.poll() is None:
        if json.loads((base / "state.json").read_text()).get("t_receipt_ns"):
            break
        time.sleep(.01)


def run(opts, evidence, meta, bench):
    config = {} if opts.offline else json.loads(opts.config.read_text())
    budget = baseline.limits(config)
    meta.update(level="R1", mode="ax background + visual drive", limits=budget)
    rows = []
    (evidence / "conditions.json").write_text(json.dumps(meta, indent=2) + "\n")
    for index, row in enumerate(plan(meta["seed"]), 1):
        variant = row["variant"]
        row.update(bench_version=meta["bench_version"], input="text", host="vm", route=meta["route"],
                   mode="drive" if variant == "visual" or opts.runner == "baseline" else "background",
                   clocks_ms=dict.fromkeys(bench.CLOCKS), status="fail")
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            fixture = ROOT / "ReactionFixture.app/Contents/MacOS/ReactionFixture"
            app = None
            try:
                if variant == "ax" and opts.runner == "hrns":
                    subprocess.run(["/usr/bin/open", "-a", "Calculator"], check=True, timeout=5)
                app = subprocess.Popen([fixture, base, variant, str(row["target"]), str(row["hold_seconds"])])
                bench.await_file(base / "ready", app)
                bench.await_file(base / "state.json", app)
                if opts.offline:
                    offline(app, base, variant, row["target"])
                elif opts.runner == "baseline":
                    desktop = baseline.Desktop(app.pid)
                    row["display_points"] = desktop.size
                    (base / "start").touch()
                    row.update(baseline.run(config["base_url"], row["phrase"], budget, desktop))
                else:
                    bundle = plistlib.loads((fixture.parents[1] / "Info.plist").read_bytes())["CFBundleIdentifier"]
                    conf = base / "config.json"
                    conf.write_text(json.dumps(dict(config, desktop_allow_drive=variant == "visual",
                                                   desktop_unattended=True)))
                    work = base / "work"
                    work.mkdir()
                    (base / "start").touch()
                    row["final_answer"] = bench.text_turn(opts, work, conf, None, bundle, row)
            except (OSError, ValueError, TimeoutError, subprocess.SubprocessError) as exc:
                row["driver_error"] = type(exc).__name__
            finally:
                try:
                    if (base / "state.json").is_file():
                        row["fixture"] = json.loads((base / "state.json").read_text())
                finally:
                    if app is not None:
                        bench.stop_process(app)
        verdict, milliseconds = grade(row.get("fixture", {}))
        row.update(reaction_verdict=verdict, reaction_ms=milliseconds, success=verdict == "pass",
                   status="pass" if verdict == "pass" else "fail")
        rows.append(row)
        (evidence / f"run-{index:02}.json").write_text(json.dumps(row, indent=2) + "\n")

    lines = ["# R1 reaction probe", "",
             "Offline trials use scripted input. Misses and incorrect clicks count as infinite.", "",
             "| Variant | Valid | p50 (ms) | p90 (ms) |", "|---|---:|---:|---:|"]
    for variant in VARIANTS:
        trials = [r for r in rows if r["variant"] == variant]
        lines.append(f"| {variant} | {sum(r['success'] for r in trials)}/10 | "
                     f"{percentile(trials, .5):.3f} | {percentile(trials, .9):.3f} |")
    report = "\n".join(lines) + "\n"
    (evidence / "README.md").write_text(report)
    print(report)
    return int(any(not r["success"] or r.get("driver_error") for r in rows))
