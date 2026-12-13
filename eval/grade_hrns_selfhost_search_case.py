"""Frozen independent Full search case-option grader; evaluation only."""
import argparse
import json
from pathlib import Path
import subprocess
import tempfile


def tool_schema(binary, preset):
    output = subprocess.check_output([str(binary), "--preset", preset, "--list-tools"],
                                     text=True, timeout=20, env={"HOME": "/tmp", "PATH": ""})
    tools = json.loads(output)
    return next(tool["function"]["parameters"] for tool in tools
                if tool["function"]["name"] == "search")


def search(binary, query, case_sensitive=None):
    with tempfile.TemporaryDirectory(prefix="hrns-search-case-grade-", dir="/tmp") as tmp:
        base = Path(tmp)
        root = base / "workspace"; root.mkdir()
        (root / "one.txt").write_text("ALPHA marker\nalpha marker\n", encoding="utf-8")
        (root / "two.txt").write_text("other\n" + "x" * 4088 + "MiXeD\n", encoding="utf-8")
        args = {"query": query}
        if case_sensitive is not None:
            args["case_sensitive"] = case_sensitive
        fixture = base / "fixture.json"
        fixture.write_text(json.dumps([{"choices": [{"message": {"role": "assistant", "tool_calls": [{
            "id": "search-one", "type": "function", "function": {"name": "search",
            "arguments": json.dumps(args)}}]}, "finish_reason": "tool_calls"}],
            "usage": {"total_tokens": 7}}, {"role": "assistant", "content": "Done."}]))
        run = subprocess.run([str(binary), "--root", str(root), "--preset", "full",
            "--fixture", str(fixture), "-p", "Search the workspace."],
            capture_output=True, text=True, timeout=30,
            env={"HOME": tmp, "PATH": "", "TMPDIR": tmp})
        state = json.loads((root / ".hrns/main.json").read_text())
        results = [message["content"] for message in state["messages"] if message["role"] == "tool"]
        try:
            result = json.loads(results[0])
        except (IndexError, ValueError):
            result = {"error": "missing or invalid tool result"}
        return {"exit": run.returncode, "result": result}


def grade(binary):
    full = tool_schema(binary, "full")
    standard = tool_schema(binary, "standard")
    folded = search(binary, "alpha", False)
    default = search(binary, "alpha")
    boundary = search(binary, "mixed", False)
    def locations(case):
        return [(item.get("path"), item.get("line"))
                for item in case["result"].get("matches", [])]
    checks = {
        "full_option_exposed": "case_sensitive" in full["properties"],
        "standard_schema_unchanged": "case_sensitive" not in standard["properties"],
        "ascii_fold_finds_both_cases": folded["exit"] == 0 and
            locations(folded) == [("one.txt", 1), ("one.txt", 2)],
        "default_remains_exact": default["exit"] == 0 and
            locations(default) == [("one.txt", 2)],
        "chunk_boundary_folds": boundary["exit"] == 0 and
            locations(boundary) == [("two.txt", 2)],
    }
    return {"pass": all(checks.values()), "checks": checks,
            "results": {"folded": folded, "default": default, "boundary": boundary}}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary", required=True, type=Path)
    result = grade(parser.parse_args().binary)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    raise SystemExit(0 if result["pass"] else 1)
