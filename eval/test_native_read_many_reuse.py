"""Offline Full fixture: short read_many rows expand a clipped range in either order."""
import json
from pathlib import Path
import subprocess
import tempfile


def run(binary: Path, long_first: bool) -> None:
    with tempfile.TemporaryDirectory(prefix="hrns-read-many-reuse-") as directory:
        root = Path(directory)
        for index in range(3):
            (root / f"short-{index}.txt").write_text(f"short {index}\n")
        (root / "long.txt").write_text("abcdefghij012345\n" * 1200)
        shorts = [{"path": f"short-{index}.txt"} for index in range(3)]
        ranges = ([{"path": "long.txt"}] + shorts if long_first
                  else shorts + [{"path": "long.txt"}])
        (root / "config.json").write_text(json.dumps({"tool_output_bytes": 16 * 1024}))
        (root / "fixture.json").write_text(json.dumps([
            {"role": "assistant", "content": None, "tool_calls": [{
                "id": "read-many-reuse", "type": "function", "function": {
                    "name": "read_many", "arguments": json.dumps({"ranges": ranges})}}]},
            {"role": "assistant", "content": "Inspected."},
        ]))
        result = subprocess.run([str(binary.resolve()), "--root", str(root),
            "--fixture", str(root / "fixture.json"), "--config", str(root / "config.json"),
            "--preset", "full", "-p", "Inspect source."], capture_output=True, text=True, timeout=30)
        assert result.returncode == 0, result.stderr[-500:]
        state = json.loads((root / ".hrns/main.json").read_text())
        tools = [row["content"] for row in state["messages"] if row.get("role") == "tool"]
        assert len(tools) == 1
        assert len(tools[0].encode()) <= 16 * 1024
        rows = json.loads(tools[0])
        assert len(rows) == 4
        short_rows = rows[1:] if long_first else rows[:3]
        long_row = rows[0] if long_first else rows[3]
        assert all(short_rows[index]["content"].startswith(f"1: short {index}\n")
                   for index in range(3))
        assert len(long_row["content"].encode()) > 4000, len(long_row["content"].encode())
        assert isinstance(long_row["next_line"], int)


def main(binary: Path) -> None:
    run(binary, False)
    run(binary, True)
    with tempfile.TemporaryDirectory(prefix="hrns-read-many-source-priority-") as directory:
        root = Path(directory)
        (root / "module.rs").write_text("fn source_line() {}\n" * 1200)
        (root / "notes.md").write_text("documentation line\n" * 1200)
        (root / "config.json").write_text(json.dumps({"tool_output_bytes": 16 * 1024}))
        (root / "fixture.json").write_text(json.dumps([
            {"role": "assistant", "content": None, "tool_calls": [{
                "id": "read-source-and-docs", "type": "function", "function": {
                    "name": "read_many", "arguments": json.dumps({"ranges": [
                        {"path": "notes.md"}, {"path": "module.rs"}]})}}]},
            {"role": "assistant", "content": "Inspected."}]))
        result = subprocess.run([str(binary.resolve()), "--root", str(root),
            "--fixture", str(root / "fixture.json"), "--config", str(root / "config.json"),
            "--preset", "full", "-p", "Inspect source."], capture_output=True, text=True, timeout=30)
        assert result.returncode == 0, result.stderr[-500:]
        state = json.loads((root / ".hrns/main.json").read_text())
        tools = [row["content"] for row in state["messages"] if row.get("role") == "tool"]
        assert len(tools) == 1 and len(tools[0].encode()) <= 16 * 1024
        docs, source = json.loads(tools[0])
        assert source["path"] == "module.rs" and docs["path"] == "notes.md"
        assert len(source["content"].encode()) > len(docs["content"].encode()), (
            len(source["content"].encode()), len(docs["content"].encode()))
        assert source["next_line"] is not None and docs["next_line"] is not None
    with tempfile.TemporaryDirectory(prefix="hrns-read-many-range-reuse-") as directory:
        root = Path(directory)
        original = "".join(f"local line_{i} = {i}\n" for i in range(1, 101))
        (root / "module.lua").write_text(original)
        calls = []
        for index, repeat in enumerate((False, False, False, True), 1):
            if index == 3:
                calls.append({"role": "assistant", "content": None, "tool_calls": [{
                    "id": "change-range", "type": "function", "function": {
                        "name": "write", "arguments": json.dumps({
                            "path": "module.lua", "content": original.replace(
                                "local line_40 = 40", "local line_40 = 400")})}}]})
            calls.append({"role": "assistant", "content": None, "tool_calls": [{
                "id": f"read-range-{index}", "type": "function", "function": {
                    "name": "read_many", "arguments": json.dumps({"ranges": [{
                        "path": "module.lua", "start_line": 40, "end_line": 42,
                        "repeat": repeat}]})}}]})
        calls.append({"role": "assistant", "content": "Inspected."})
        (root / "fixture.json").write_text(json.dumps(calls))
        result = subprocess.run([str(binary.resolve()), "--root", str(root),
            "--fixture", str(root / "fixture.json"), "--preset", "full", "-p",
            "Inspect a specific source range."], capture_output=True, text=True, timeout=30)
        assert result.returncode == 0, result.stderr[-500:]
        state = json.loads((root / ".hrns/main.json").read_text())
        tools = [json.loads(row["content"])[0] for row in state["messages"]
                 if row.get("role") == "tool" and row["content"].startswith("[")]
        assert len(tools) == 4, tools
        assert tools[0]["content"].startswith("40: local line_40")
        assert tools[1]["content"] == "" and tools[1]["already_read_through"] >= 42, tools[1]
        assert tools[2]["content"].startswith("40: local line_40 = 400"), tools[2]
        assert tools[3]["content"].startswith("40: local line_40 = 400"), tools[3]
    print("read_many short-row reuse in both orders: passed")


if __name__ == "__main__":
    import sys
    main(Path(sys.argv[1]))
