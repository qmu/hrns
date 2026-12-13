"""Independent fixed-response check for Full edit_many content hash guards."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile


ORIGINAL = {"a.txt": "before old A after", "b.txt": "before old B after"}


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def run_case(binary, changes):
    with tempfile.TemporaryDirectory(prefix="hrns-edit-guard-grade-", dir="/tmp") as tmp:
        root = Path(tmp) / "workspace"; root.mkdir()
        for name, content in ORIGINAL.items():
            (root / name).write_text(content)
        fixture = Path(tmp) / "fixture.json"
        fixture.write_text(json.dumps([{"choices": [{"message": {"role": "assistant", "tool_calls": [{
            "id": "batch", "type": "function", "function": {"name": "edit_many",
            "arguments": json.dumps({"changes": changes})}}]}, "finish_reason": "tool_calls"}],
            "usage": {"total_tokens": 7}}, {"role": "assistant", "content": "Done."}]))
        run = subprocess.run([str(binary), "--root", str(root), "--preset", "full",
            "--fixture", str(fixture), "-p", "Apply guarded edits."],
            capture_output=True, text=True, timeout=30,
            env={"HOME": tmp, "PATH": "", "TMPDIR": tmp})
        state = json.loads((root / ".hrns/main.json").read_text())
        tool = [message["content"] for message in state["messages"] if message["role"] == "tool"]
        return {"exit": run.returncode, "files": {name: (root / name).read_text()
            for name in ORIGINAL}, "tool": tool[:1]}


def grade(binary):
    changes = [
        {"path": "a.txt", "old": "old A", "new": "new A", "expected_sha256": digest(ORIGINAL["a.txt"])},
        {"path": "b.txt", "old": "old B", "new": "new B", "expected_sha256": digest(ORIGINAL["b.txt"])},
    ]
    valid = run_case(binary, changes)
    bad_hash = [changes[0], dict(changes[1], expected_sha256="0" * 64)]
    mismatch = run_case(binary, bad_hash)
    unchecked = run_case(binary, [{key: row[key] for key in ("path", "old", "new")}
        for row in changes])
    def error(case):
        try:
            value = json.loads(case["tool"][0])
            return value.get("error") if isinstance(value, dict) else None
        except (IndexError, ValueError):
            return None
    updated = {"a.txt": "before new A after", "b.txt": "before new B after"}
    checks = {
        "matching_hashes_apply": valid["exit"] == 0 and valid["files"] == updated and not error(valid),
        "mismatch_prevents_all_writes": mismatch["exit"] == 0 and mismatch["files"] == ORIGINAL
            and bool(error(mismatch)) and "unknown argument" not in error(mismatch),
        "optional_guard_keeps_existing_edits": unchecked["exit"] == 0
            and unchecked["files"] == updated and not error(unchecked),
    }
    return {"pass": all(checks.values()), "checks": checks,
        "tool_results": {"valid": valid["tool"], "mismatch": mismatch["tool"]}}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary", type=Path, required=True)
    args = parser.parse_args()
    result = grade(args.binary)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    raise SystemExit(0 if result["pass"] else 1)
