"""Independent actual-Full-TUI grade for a second named source hint."""
import argparse
import json
from pathlib import Path
import tempfile

from test_native_terminal import Terminal
from test_native_web import call


def inspect(binary, first, second, prompt):
    with tempfile.TemporaryDirectory(prefix="hrns-second-source-grade-", dir="/tmp") as tmp:
        base = Path(tmp)
        root = base / "workspace"
        root.mkdir()
        for name, content in (("src/first.rs", first), ("lua/second.lua", second)):
            path = root / name
            path.parent.mkdir(exist_ok=True)
            path.write_text(content)
        fixture = base / "fixture.json"
        fixture.write_text(json.dumps([call("inspect_project", {}),
                                       {"role": "assistant", "content": "Inspected both files."}]))
        terminal = Terminal(root, fixture, binary=binary)
        try:
            terminal.wait("hrns Full")
            terminal.send(prompt + "\r")
            terminal.wait("Inspected both files.", seconds=15)
            events = [json.loads(line) for line in (root / ".hrns/main.jsonl").read_text().splitlines()]
            raw = next(row["result"] for row in events if row.get("type") == "tool_end"
                       and row.get("name") == "inspect_project")
            terminal.send("/quit\r")
            exited = terminal.finish() == 0
            restored = json.loads(terminal.restored.read_text()) is True
            return json.loads(raw), len(raw.encode()), exited and restored
        finally:
            terminal.close()


def grade(binary):
    first = "".join(f"fn filler_{i}() {{}}\n" for i in range(800))
    first += "fn automatic_recovery_receipt() {}\n"
    second = "".join(f"local filler_{i} = {i}\n" for i in range(800))
    second += "local function reconcile_payload() return true end\n"
    long, size, terminal_ok = inspect(binary, first, second,
        "In src/first.rs improve automatic recovery; in lua/second.lua improve reconcile payload.")
    short, short_size, short_terminal_ok = inspect(binary, "fn short() {}\n", "return 7\n",
        "Inspect src/first.rs and lua/second.lua.")
    first_rows = long.get("target_matches", {}).get("matches", [])
    second_rows = long.get("additional_matches", {}).get("matches", [])
    checks = {
        "terminal_restored": terminal_ok and short_terminal_ok,
        "both_named_sources": long.get("target_source", {}).get("path") == "src/first.rs"
            and long.get("additional_source", {}).get("path") == "lua/second.lua",
        "first_hint_retained": long.get("target_matches", {}).get("query") == "automatic"
            and bool(first_rows) and first_rows[0].get("line") == 801,
        "second_hint_locates_line": long.get("additional_matches", {}).get("query") == "reconcile"
            and bool(second_rows) and second_rows[0].get("line") == 801
            and "reconcile_payload" in second_rows[0].get("text", ""),
        "bounded_output": size <= 16 * 1024 and short_size <= 16 * 1024,
        "short_source_unchanged": short.get("additional_source", {}).get("path") == "lua/second.lua"
            and "return 7" in short.get("additional_source", {}).get("content", "")
            and "additional_matches" not in short,
    }
    return {"pass": all(checks.values()), "checks": checks,
            "long_result_bytes": size, "short_result_bytes": short_size}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary", required=True, type=Path)
    result = grade(parser.parse_args().binary)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    raise SystemExit(0 if result["pass"] else 1)
