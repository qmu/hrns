"""Independent offline grade for Full's exact JavaScript source-check receipts."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile


def call(name, arguments):
    return {"role": "assistant", "content": None, "tool_calls": [{
        "id": name, "type": "function", "function": {
            "name": name, "arguments": json.dumps(arguments)}}]}


def run_case(binary, node, changed, checks):
    with tempfile.TemporaryDirectory(prefix="hrns-js-check-grade-", dir="/tmp") as tmp:
        base = Path(tmp)
        root = base / "workspace"
        root.mkdir()
        for name in ("first.js", "second.js", "other.js"):
            (root / name).write_text("console.log(1)\n")
        fixture = base / "fixture.json"
        fixture.write_text(json.dumps([
            (call("edit", {"path": changed[0], "old": "console.log(1)",
                "new": "console.log(2)"}) if len(changed) == 1 else
             call("edit_many", {"changes": [
                {"path": name, "old": "console.log(1)", "new": "console.log(2)"}
                for name in changed]})),
            *(call("exec", {"argv": [node, "--check", name]}) for name in checks),
            call("plan", {"finish": "Checked changed JavaScript sources."}),
        ]))
        run = subprocess.run([str(binary), "--root", str(root), "--preset", "full",
            "--fixture", str(fixture), "-p", "Update and check JavaScript sources."],
            capture_output=True, text=True, timeout=40,
            env={"HOME": tmp, "PATH": f"{Path(node).parent}:/usr/bin:/bin", "TMPDIR": tmp})
        journal = root / ".hrns/main.jsonl"
        rows = [json.loads(line) for line in journal.read_text().splitlines()] if journal.exists() else []
        done = [row for row in rows if row.get("type") == "done"]
        return {"exit": run.returncode, "status": done[-1].get("status") if done else None,
            "changed": {name: (root / name).read_text() for name in changed},
            "error": run.stderr[-300:] if run.returncode else None}


def grade(binary):
    node = shutil.which("node")
    if not node:
        raise RuntimeError("node required for frozen grade")
    cases = {
        "matching_single": run_case(binary, node, ("first.js",), ("first.js",)),
        "unrelated_single": run_case(binary, node, ("first.js",), ("other.js",)),
        "one_of_two": run_case(binary, node, ("first.js", "second.js"), ("first.js",)),
        "both": run_case(binary, node, ("first.js", "second.js"), ("first.js", "second.js")),
    }
    expected = {"matching_single": "completed", "unrelated_single": "partial",
                "one_of_two": "partial", "both": "completed"}
    checks = {name: cases[name]["exit"] == 0 and cases[name]["status"] == status
              for name, status in expected.items()}
    checks["edits_applied"] = all(all(text == "console.log(2)\n"
        for text in case["changed"].values()) for case in cases.values())
    return {"pass": all(checks.values()), "checks": checks, "observed": cases}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary", type=Path, required=True)
    args = parser.parse_args()
    result = grade(args.binary)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    raise SystemExit(0 if result["pass"] else 1)
