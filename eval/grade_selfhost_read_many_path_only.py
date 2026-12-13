"""Independent offline grade for Full's path-only multi-file source inspection."""
import argparse
import json
from pathlib import Path
import subprocess
import tempfile


def grade(binary):
    with tempfile.TemporaryDirectory(prefix="hrns-read-many-grade-") as name:
        root = Path(name)
        (root / "long.txt").write_text("first\n" + "line\n" * 300)
        (root / "short.txt").write_text("one\ntwo\nthree\n")
        fixture = root / "fixture.json"
        fixture.write_text(json.dumps([
            {"role": "assistant", "content": None, "tool_calls": [{
                "id": "many", "type": "function", "function": {
                    "name": "read_many", "arguments": json.dumps({"ranges": [
                        {"path": "long.txt"},
                        {"path": "short.txt", "start_line": 2, "end_line": 2},
                        {"path": "missing.txt"},
                    ]})}}]},
            {"role": "assistant", "content": "Inspected."},
        ]))
        proc = subprocess.run([str(binary), "--root", str(root), "--fixture", str(fixture),
                               "--preset", "full", "-p", "Inspect source files."],
                              capture_output=True, text=True, timeout=30)
        if proc.returncode:
            return {"passed": False, "reason": "run_failed", "returncode": proc.returncode,
                    "stderr": proc.stderr[-600:]}
        state = json.loads((root / ".hrns/main.json").read_text())
        results = [message["content"] for message in state["messages"]
                   if message.get("role") == "tool"]
        if len(results) != 1:
            return {"passed": False, "reason": "tool_result_count", "count": len(results)}
        try:
            rows = json.loads(results[0])
        except json.JSONDecodeError:
            return {"passed": False, "reason": "non_json_result", "result": results[0][:600]}
        if not isinstance(rows, list) or len(rows) != 3 or any(not isinstance(row, dict) for row in rows):
            return {"passed": False, "reason": "non_independent_result", "result": results[0][:600]}
        checks = {
            "three_independent_results": True,
            "path_only_starts_at_one": rows[0].get("start_line") == 1
                and rows[0].get("content", "").startswith("1: first"),
            "large_file_has_cursor": isinstance(rows[0].get("next_line"), int)
                and 1 < rows[0]["next_line"] <= 301,
            "explicit_range_preserved": rows[1].get("content") == "2: two",
            "missing_file_is_local_error": isinstance(rows[2].get("error"), str),
        }
        return {"passed": all(checks.values()), "checks": checks}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("binary", type=Path)
    args = parser.parse_args()
    result = grade(args.binary.resolve())
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result["passed"] else 1)
