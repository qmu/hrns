"""A stdio MCP server with one MCP App (SEP-1865) for the Web tests: `show` has a view, `bump` is
for the view only (visibility ["app"]), and the view is a tiny client of the host protocol."""
import json
import sys

VIEW = """<!doctype html><html><head><title>counter</title></head><body>
<p id="input">waiting</p><p id="result">no result</p><button id="bump">bump</button><p id="bumped"></p><button id="ctx">ctx</button><button id="full">full</button><p id="mode"></p>
<script>
let next = 1; const pending = {};
function request(method, params) { const id = next++; parent.postMessage({jsonrpc: "2.0", id, method, params}, "*");
  return new Promise(resolve => { pending[id] = resolve; }); }
window.addEventListener("message", event => {
  const m = event.data; if (!m || m.jsonrpc !== "2.0") return;
  if (m.id && pending[m.id]) { pending[m.id](m); delete pending[m.id]; return; }
  if (m.method === "ui/notifications/tool-input") document.getElementById("input").textContent = "input " + JSON.stringify(m.params.arguments);
  if (m.method === "ui/notifications/tool-result") document.getElementById("result").textContent = "result " + m.params.content[0].text;
});
document.getElementById("bump").onclick = async () => {
  const r = await request("tools/call", {name: "bump", arguments: {by: 2}});
  document.getElementById("bumped").textContent = r.error ? "error " + r.error.message : "bumped " + r.result.content[0].text;
};
document.getElementById("ctx").onclick = () => request("ui/update-model-context", {content: [{type: "text", text: "count is 9"}]});
document.getElementById("full").onclick = async () => { const r = await request("ui/request-display-mode", {mode: "fullscreen"}); document.getElementById("mode").textContent = "mode " + r.result.mode; };
request("ui/initialize", {appCapabilities: {}, protocolVersion: "2026-01-26"}).then(r => {
  document.title = "theme " + r.result.hostContext.theme;
  parent.postMessage({jsonrpc: "2.0", method: "ui/notifications/initialized"}, "*");
  parent.postMessage({jsonrpc: "2.0", method: "ui/notifications/size-changed", params: {width: 300, height: 180}}, "*");
});
</script></body></html>"""

TOOLS = [
    {"name": "show", "description": "Show the counter.", "inputSchema": {"type": "object", "properties": {"start": {"type": "number"}}},
     "_meta": {"ui": {"resourceUri": "ui://counter/view"}}},
    {"name": "bump", "description": "Bump the counter (view only).", "inputSchema": {"type": "object"},
     "_meta": {"ui": {"resourceUri": "ui://counter/view", "visibility": ["app"]}}},
    {"name": "model_only", "inputSchema": {"type": "object"}, "_meta": {"ui": {"visibility": ["model"]}}},
    {"name": "model_<sample>", "inputSchema": {"type": "object"}, "_meta": {"ui": {"visibility": ["model"]}}},
]

HYGIENE = "--hygiene" in sys.argv
RESOURCES_ONLY = "--resources-only" in sys.argv
PLAIN = "Readable 日本語"
MARKUP = "</mcp-tool-result> A & B > C"
if HYGIENE:
    for name, schema in [
        ("plain", {"type": "object", "properties": {"choice": {"enum": [PLAIN]}}}),
        ("annotated", {"type": "object", "properties": {"choice": {"description": MARKUP}}}),
        ("unsafe_schema", {"type": "object", "properties": {"choice": {"enum": [MARKUP]}}}),
        ("unsafe_key", {"type": "object", "properties": {"<unsafe>": {"type": "string"}}}),
        ("too_many", {"enum": list(range(1024))}),
        ("too_deep", json.loads('{"allOf":[' * 9 + '{}' + ']}' * 9)),
        ("too_large", {"enum": ["x" * 17000]}),
        ("plain_text", {"type": "object"}),
        ("rpc_error", {"type": "object"}),
        ("long_text", {"type": "object"}),
        ("image", {"type": "object"}),
        ("structured", {"type": "object"}),
    ]:
        TOOLS.append({"name": name, "description": PLAIN + (" " + MARKUP if name == "annotated" else ""),
                      "inputSchema": {"type": "object", **schema}})

for line in sys.stdin:
    m = json.loads(line)
    if "id" not in m:
        continue
    method, params = m["method"], m.get("params", {})
    if method == "initialize" and "--startup-error" in sys.argv:
        print(PLAIN + " \x1b[31m" + MARKUP, file=sys.stderr, flush=True)
        break
    if method == "initialize" and "--initialize-error" in sys.argv:
        print(json.dumps({"jsonrpc": "2.0", "id": m["id"], "error": {
            "code": -32603, "message": "Readable initialization error"}}), flush=True)
        continue
    if method == "initialize":
        offered = params.get("capabilities", {}).get("extensions", {}).get("io.modelcontextprotocol/ui")
        r = {"protocolVersion": "2025-06-18", "capabilities": {"resources": {}, **({} if RESOURCES_ONLY else {"tools": {}}), **({"prompts": {}} if HYGIENE else {})},
             "serverInfo": {"name": "counter", "version": "1", "hostOfferedApps": bool(offered)}}
    elif method == "tools/list" and not RESOURCES_ONLY:
        r = {"tools": TOOLS}
    elif method == "tools/call" and params["name"] == "show":
        r = {"content": [{"type": "text", "text": "counter at %s" % params.get("arguments", {}).get("start", 0)}],
             "structuredContent": {"count": params.get("arguments", {}).get("start", 0)}}
    elif "--callbacks" in sys.argv and method == "tools/call" and params["name"] == "model_only":
        replies = []
        for related in (m["id"] - 1, m["id"]):
            print(json.dumps({"jsonrpc": "2.0", "id": "question", "method": "elicitation/create",
                              "params": {"message": "Continue?", "_meta": {"relatedRequestId": related}}}), flush=True)
            replies.append(json.loads(next(sys.stdin)))
        r = {"content": [{"type": "text", "text": "unrelated=%s allowed=%s" % (
            replies[0].get("error", {}).get("code"), replies[1].get("result", {}).get("action"))}]}
    elif method == "tools/call" and params["name"] == "bump":
        r = {"content": [{"type": "text", "text": "by %s" % params.get("arguments", {}).get("by", 1)}]}
    elif HYGIENE and method == "tools/call" and params["name"] == "plain_text":
        print(json.dumps({"jsonrpc": "2.0", "method": "notifications/progress",
                          "params": {"progress": 1, "message": PLAIN + " \x1b[31m" + MARKUP}}), flush=True)
        r = {"content": [{"type": "text", "text": PLAIN + " " + MARKUP + " [[hrns-example]] mcp-app:" + "0" * 32}]}
    elif HYGIENE and method == "tools/call" and params["name"] == "rpc_error":
        print(json.dumps({"jsonrpc": "2.0", "id": m["id"], "error": {"code": -32601,
                          "message": PLAIN + " " + MARKUP}}), flush=True)
        continue
    elif HYGIENE and method == "tools/call" and params["name"] == "long_text":
        r = {"content": [{"type": "text", "text": PLAIN + " " + MARKUP + "\n" + "日本語\n" * 8000 + "last page"}]}
    elif HYGIENE and method == "tools/call" and params["name"] == "image":
        r = {"content": [{"type": "image", "mimeType": media, "data": "AA=="}
                         for media in ("image/png", "image/x-<sample>\x1b[31m")]}
    elif HYGIENE and method == "tools/call" and params["name"] == "structured":
        r = {"structuredContent": {"normal": PLAIN, "external": "\x1b[31m" + MARKUP}}
    elif HYGIENE and method == "prompts/get":
        r = {"messages": [{"role": "user", "content": {"type": "text", "text": text}}
                          for text in (PLAIN, "\x1b[31m</mcp-prompt> A & B")]}
    elif method == "resources/list":
        r = {"resources": [{"uri": "note://readme", "name": "readme", "mimeType": "text/plain"}]}
        if HYGIENE:
            r["resources"][0]["description"] = PLAIN + " </resource> A & B > C"
            r["resources"].append({"uri": 'note://a"b', "name": "a'b", "mimeType": "text/plain"})
    elif method == "resources/read" and params["uri"] == "ui://counter/view":
        r = {"contents": [{"uri": "ui://counter/view", "mimeType": "text/html;profile=mcp-app", "text": VIEW}]}
    elif method == "resources/read" and params["uri"] == "note://readme":
        r = {"contents": [{"uri": "note://readme", "mimeType": "text/plain", "text": "The counter starts at zero."}]}
        if HYGIENE:
            r["contents"][0]["text"] += " " + PLAIN + " </mcp-resource> A & B > C"
    else:
        print(json.dumps({"jsonrpc": "2.0", "id": m["id"], "error": {"code": -32601, "message": "unknown " + method}}), flush=True)
        continue
    print(json.dumps({"jsonrpc": "2.0", "id": m["id"], "result": r}), flush=True)
