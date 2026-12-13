"""Frozen offline process grade for Full read_many output allocation."""
import argparse
import json
from pathlib import Path
import subprocess
import tempfile


def run(binary, ranges, name):
    with tempfile.TemporaryDirectory(prefix="hrns-read-many-allocation-") as directory:
        root = Path(directory)
        (root / "long.txt").write_text("abcdefghij012345\n" * 500)
        for index in range(3):
            (root / f"short-{index}.txt").write_text(f"short {index}\n")
        fixture = root / "fixture.json"
        fixture.write_text(json.dumps([
            {"role": "assistant", "content": None, "tool_calls": [{"id": name,
                "type": "function", "function": {"name": "read_many",
                "arguments": json.dumps({"ranges": ranges})}}]},
            {"role": "assistant", "content": "Inspected."},
        ]))
        process = subprocess.run([str(binary), "--root", str(root), "--fixture", str(fixture),
            "--preset", "full", "-p", "Inspect source."], capture_output=True, text=True,
            timeout=30)
        if process.returncode:
            return {"error": process.stderr[-500:], "returncode": process.returncode}
        state = json.loads((root / ".hrns/main.json").read_text())
        results = [row["content"] for row in state["messages"] if row.get("role") == "tool"]
        if len(results) != 1:
            return {"error": "tool result count", "count": len(results)}
        try:
            return json.loads(results[0])
        except json.JSONDecodeError:
            return {"error": "non-JSON tool result", "bytes": len(results[0])}


def grade(binary):
    one = run(binary, [{"path": "long.txt"}], "one")
    four = run(binary, [{"path": "long.txt"}, *[
        {"path": f"short-{index}.txt"} for index in range(3)]], "four")
    checks = {
        "single_range_uses_available_output": isinstance(one, list) and len(one) == 1
            and len(one[0].get("content", "")) > 3000,
        "single_range_retains_cursor": isinstance(one, list) and len(one) == 1
            and isinstance(one[0].get("next_line"), int),
        "four_ranges_remain_independent": isinstance(four, list) and len(four) == 4
            and all(isinstance(row, dict) and "content" in row for row in four)
            and all(four[index + 1]["content"].startswith(f"1: short {index}\n") for index in range(3)),
        "four_range_long_file_has_cursor": isinstance(four, list) and len(four) == 4
            and isinstance(four[0].get("next_line"), int),
    }
    return {"passed": all(checks.values()), "checks": checks,
        "single_content_bytes": len(one[0].get("content", "")) if isinstance(one, list) and one else None,
        "one_error": one if isinstance(one, dict) else None,
        "four_error": four if isinstance(four, dict) else None}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("binary", type=Path)
    args = parser.parse_args()
    result = grade(args.binary.resolve())
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result["passed"] else 1)
