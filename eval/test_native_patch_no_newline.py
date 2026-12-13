"""Frozen actual-binary Full apply_patch cases for final-newline markers."""
import json
from pathlib import Path
import subprocess
import tempfile


def run(binary, original, patch, expected, *, success=True):
    with tempfile.TemporaryDirectory(prefix="hrns-patch-newline-") as directory:
        root = Path(directory)
        (root / "script.lua").write_bytes(original)
        (root / "fixture.json").write_text(json.dumps([
            {"role": "assistant", "content": None, "tool_calls": [{
                "id": "patch-newline", "type": "function", "function": {
                    "name": "apply_patch", "arguments": json.dumps({
                        "path": "script.lua", "patch": patch})}}]},
            {"role": "assistant", "content": "Patch attempted."},
        ]))
        process = subprocess.run([str(binary.resolve()), "--root", str(root),
            "--fixture", str(root / "fixture.json"), "--preset", "full", "-p",
            "Apply the exact source patch."], capture_output=True, text=True, timeout=30)
        assert process.returncode == 0, process.stderr[-500:]
        state = json.loads((root / ".hrns/main.json").read_text())
        tools = [row for row in state["messages"] if row.get("role") == "tool"]
        assert len(tools) == 1, tools
        assert ("error" not in json.loads(tools[0]["content"])) == success, tools[0]
        assert (root / "script.lua").read_bytes() == expected


def main(binary):
    marker = "\\ No newline at end of file\n"
    run(binary, b"return 1\n", "@@ -1 +1 @@\n-return 1\n+return 2\n",
        b"return 2\n")
    run(binary, b"return 1\n", "@@ -1 +1 @@\n-return 1\n+return 2\n" + marker,
        b"return 2")
    run(binary, b"return 1", "@@ -1 +1 @@\n-return 1\n" + marker
        + "+return 2\n", b"return 2\n")
    run(binary, b"return 1", "@@ -1 +1 @@\n-return 1\n" + marker
        + "+return 2\n" + marker, b"return 2")
    run(binary, b"return 1\n", "@@ -1 +1 @@\n-return 1\n" + marker
        + "+return 2\n", b"return 1\n", success=False)
    run(binary, b"return 1\n", "@@ -1 +1 @@\n-return 1\n+return 2\n"
        + marker + marker, b"return 1\n", success=False)
    print("Full apply_patch final-newline marker cases: passed")


if __name__ == "__main__":
    import sys
    main(Path(sys.argv[1]))
