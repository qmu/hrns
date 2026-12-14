"""Scripted stdio server for MCP catalogue and request-shape tests."""
import json
import pathlib
import sys

root, name, count = pathlib.Path(sys.argv[1]), sys.argv[2], int(sys.argv[3])
with (root / "started").open("a") as starts:
    starts.write(name + "\n")

for line in sys.stdin:
    request = json.loads(line)
    if "id" not in request:
        continue
    method = request["method"]
    if method == "initialize":
        result = {"protocolVersion": "2025-06-18", "capabilities": {"tools": {}, "resources": {}},
                  "serverInfo": {"name": "fixture", "version": "1"}}
    elif method == "tools/list":
        changed = (root / f"{name}-changed").exists()
        padding = ("y" if changed else "x") * 288
        result = {"tools": [{"name": f"tool_{i:02}", "description": padding,
                            "inputSchema": {"type": "object"}} for i in range(1, count + 1)]}
        malformed = root / f"{name}-malformed"
        if malformed.exists():
            result = json.loads(malformed.read_text())
    elif method == "tools/call":
        with (root / "called").open("a") as called:
            called.write(name + "\n")
        result = {"content": [{"type": "text", "text": f"called {name}/{request['params']['name']}"}]}
    elif method == "resources/read":
        result = {"contents": [{"uri": "note://example", "text": f"resource {name}"}]}
    else:
        print(json.dumps({"jsonrpc": "2.0", "id": request["id"],
                          "error": {"code": -32601, "message": "unknown method"}}), flush=True)
        continue
    print(json.dumps({"jsonrpc": "2.0", "id": request["id"], "result": result}), flush=True)
