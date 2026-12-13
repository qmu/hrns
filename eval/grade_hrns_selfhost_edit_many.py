"""Independent fixed-response check for Full's multi-file exact edit tool."""
import argparse
import json
from pathlib import Path
import subprocess
import tempfile


def call(changes):
    return {"choices": [{"message": {"role": "assistant", "tool_calls": [{
        "id": "edit-many", "type": "function", "function": {
            "name": "edit_many", "arguments": json.dumps({"changes": changes})}}]},
        "finish_reason": "tool_calls"}], "usage": {"total_tokens": 7}}


def run_case(binary, changes, original):
    with tempfile.TemporaryDirectory(prefix="hrns-edit-many-grade-", dir="/tmp") as tmp:
        root = Path(tmp) / "workspace"
        root.mkdir()
        for name, content in original.items():
            (root / name).write_text(content)
        fixture = Path(tmp) / "fixture.json"
        fixture.write_text(json.dumps([call(changes), {"role": "assistant", "content": "Done."}]))
        result = subprocess.run([str(binary), "--root", str(root), "--preset", "full",
            "--fixture", str(fixture), "-p", "Apply exact edits."],
            capture_output=True, text=True, timeout=30,
            env={"HOME": tmp, "PATH": "", "TMPDIR": tmp})
        state = json.loads((root / ".hrns" / "main.json").read_text())
        tool = [message["content"] for message in state["messages"] if message["role"] == "tool"]
        return {"exit": result.returncode, "files": {name: (root / name).read_text()
            for name in original}, "tool": tool[:1]}


def grade(binary):
    two = [{"path": "a.txt", "old": "old A", "new": "new A"},
           {"path": "b.txt", "old": "old B", "new": "new B"}]
    original = {"a.txt": "before old A after", "b.txt": "before old B after"}
    success = run_case(binary, two, original)
    missing = run_case(binary, [two[0], {"path": "b.txt", "old": "absent", "new": "new B"}], original)
    duplicate = run_case(binary, [two[0], {"path": "a.txt", "old": "before", "new": "after"}], original)
    def error(case):
        try:
            value = json.loads(case["tool"][0])
            return value.get("error") if isinstance(value, dict) else None
        except (IndexError, ValueError):
            return None
    checks = {
        "two_files_changed": success["exit"] == 0 and success["files"] == {
            "a.txt": "before new A after", "b.txt": "before new B after"} and not error(success),
        "missing_match_preflight": missing["exit"] == 0 and missing["files"] == original
            and error(missing) and "unknown tool" not in error(missing),
        "duplicate_path_preflight": duplicate["exit"] == 0 and duplicate["files"] == original
            and error(duplicate) and "unknown tool" not in error(duplicate),
    }
    return {"pass": all(checks.values()), "checks": checks,
        "tool_results": {"success": success["tool"], "missing": missing["tool"],
                         "duplicate": duplicate["tool"]}}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary", type=Path, required=True)
    args = parser.parse_args()
    result = grade(args.binary)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    raise SystemExit(0 if result["pass"] else 1)
