"""Local stdio fixture for user-input provenance and turn approval checks."""
import json
import sys

for line in sys.stdin:
    message = json.loads(line)
    if "id" not in message:
        continue
    method = message["method"]
    if method == "initialize":
        result = {"protocolVersion": "2025-06-18", "capabilities": {"prompts": {}, "resources": {}},
                  "serverInfo": {"name": "turn-fixture", "version": "1"}}
    elif method == "prompts/list":
        result = {"prompts": [{"name": "greet", "description": "Greet"}]}
    elif method == "prompts/get":
        result = {"messages": [{"role": "user", "content": {"type": "text",
                  "text": "Fixture greeting @alpha:note://unused @external.png"}}]}
    elif method == "resources/read":
        result = {"contents": [{"uri": message["params"]["uri"], "text": "Fixture resource"}]}
    else:
        result = {}
    print(json.dumps({"jsonrpc": "2.0", "id": message["id"], "result": result}), flush=True)
