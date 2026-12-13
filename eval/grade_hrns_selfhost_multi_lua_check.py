"""Independent offline grade for Full's multiple-Lua-edit completion receipts."""
import argparse
import json
from pathlib import Path
import subprocess
import tempfile


def call(name, arguments):
    return {"role": "assistant", "content": None, "tool_calls": [{
        "id": name, "type": "function", "function": {
            "name": name, "arguments": json.dumps(arguments)}}]}


def run_case(binary, checks):
    with tempfile.TemporaryDirectory(prefix="hrns-multi-lua-grade-", dir="/tmp") as tmp:
        base = Path(tmp)
        root = base / "workspace"
        root.mkdir()
        for name in ("first.lua", "second.lua"):
            (root / name).write_text("return 1\n")
        fixture = base / "fixture.json"
        fixture.write_text(json.dumps([
            call("edit_many", {"changes": [
                {"path": "first.lua", "old": "return 1", "new": "return 2"},
                {"path": "second.lua", "old": "return 1", "new": "return 3"}]}),
            *(call("lua_syntax", {"path": name}) for name in checks),
            call("plan", {"finish": "Checked the changed Lua sources."}),
        ]))
        run = subprocess.run([str(binary), "--root", str(root), "--preset", "full",
            "--fixture", str(fixture), "-p", "Update and check both Lua files."],
            capture_output=True, text=True, timeout=30,
            env={"HOME": tmp, "PATH": "", "TMPDIR": tmp})
        journal = root / ".hrns/main.jsonl"
        rows = [json.loads(line) for line in journal.read_text().splitlines()] if journal.exists() else []
        done = [row for row in rows if row.get("type") == "done"]
        return {"exit": run.returncode, "status": done[-1].get("status") if done else None,
            "first": (root / "first.lua").read_text(),
            "second": (root / "second.lua").read_text(),
            "error": run.stderr[-300:] if run.returncode else None}


def grade(binary):
    both = run_case(binary, ("first.lua", "second.lua"))
    one = run_case(binary, ("first.lua",))
    repeated = run_case(binary, ("first.lua", "first.lua"))
    checks = {
        "both_checked_can_finish": both["status"] == "completed",
        "one_unchecked_stays_partial": one["status"] == "partial",
        "repeated_check_does_not_replace_missing_path": repeated["status"] == "partial",
        "edits_applied": all(row["first"] == "return 2\n" and row["second"] == "return 3\n"
                             for row in (both, one, repeated)),
        "runs_returned": all(row["exit"] == 0 for row in (both, one, repeated)),
    }
    return {"pass": all(checks.values()), "checks": checks,
        "observed": {"both": both, "one": one, "repeated": repeated}}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary", type=Path, required=True)
    args = parser.parse_args()
    result = grade(args.binary)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    raise SystemExit(0 if result["pass"] else 1)
