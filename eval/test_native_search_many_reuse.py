"""Offline Full fixture: search_many gives unused room to a clipped query in either order."""
import json
from pathlib import Path
import subprocess
import tempfile


def run(binary: Path, broad_first: bool) -> None:
    with tempfile.TemporaryDirectory(prefix="hrns-search-many-reuse-") as directory:
        base = Path(directory)
        root = base / "workspace"
        root.mkdir()
        (root / "long.txt").write_text("".join(f"needle value {index}\n" for index in range(500)))
        quiet = [{"query": f"absent-{index}"} for index in range(3)]
        broad_query = {"query": "needle", "max_matches": 64}
        queries = ([broad_query] + quiet if broad_first else quiet + [broad_query])
        config = base / "config.json"
        config.write_text(json.dumps({"tool_output_bytes": 8192}))
        fixture = base / "fixture.json"
        fixture.write_text(json.dumps([
            {"role": "assistant", "content": None, "tool_calls": [{
                "id": "search-many-reuse", "type": "function", "function": {
                    "name": "search_many", "arguments": json.dumps({"queries": queries})}}]},
            {"role": "assistant", "content": "Inspected."},
        ]))
        result = subprocess.run([str(binary.resolve()), "--root", str(root),
            "--fixture", str(fixture), "--config", str(config), "--preset", "full",
            "-p", "Search source."],
            capture_output=True, text=True, timeout=30)
        assert result.returncode == 0, result.stderr[-500:]
        state = json.loads((root / ".hrns/main.json").read_text())
        tools = [row["content"] for row in state["messages"] if row.get("role") == "tool"]
        assert len(tools) == 1
        assert len(tools[0].encode()) <= 8192
        rows = json.loads(tools[0])
        assert len(rows) == 4
        broad = rows[0] if broad_first else rows[3]
        quiet_rows = rows[1:] if broad_first else rows[:3]
        assert all(row["matches"] == [] and row["truncated"] is False for row in quiet_rows)
        assert len(broad["matches"]) > 40, len(broad["matches"])
        assert broad["truncated"] is True


def main(binary: Path) -> None:
    run(binary, False)
    run(binary, True)
    print("search_many short-row reuse in both orders: passed")


if __name__ == "__main__":
    import sys
    main(Path(sys.argv[1]))
