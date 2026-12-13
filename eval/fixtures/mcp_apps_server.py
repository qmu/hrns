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
]

for line in sys.stdin:
    m = json.loads(line)
    if "id" not in m:
        continue
    method, params = m["method"], m.get("params", {})
    if method == "initialize":
        offered = params.get("capabilities", {}).get("extensions", {}).get("io.modelcontextprotocol/ui")
        r = {"protocolVersion": "2025-06-18", "capabilities": {"tools": {}, "resources": {}},
             "serverInfo": {"name": "counter", "version": "1", "hostOfferedApps": bool(offered)}}
    elif method == "tools/list":
        r = {"tools": TOOLS}
    elif method == "tools/call" and params["name"] == "show":
        r = {"content": [{"type": "text", "text": "counter at %s" % params.get("arguments", {}).get("start", 0)}],
             "structuredContent": {"count": params.get("arguments", {}).get("start", 0)}}
    elif method == "tools/call" and params["name"] == "bump":
        r = {"content": [{"type": "text", "text": "by %s" % params.get("arguments", {}).get("by", 1)}]}
    elif method == "resources/list":
        r = {"resources": [{"uri": "note://readme", "name": "readme", "mimeType": "text/plain"}]}
    elif method == "resources/read" and params["uri"] == "ui://counter/view":
        r = {"contents": [{"uri": "ui://counter/view", "mimeType": "text/html;profile=mcp-app", "text": VIEW}]}
    elif method == "resources/read" and params["uri"] == "note://readme":
        r = {"contents": [{"uri": "note://readme", "mimeType": "text/plain", "text": "The counter starts at zero."}]}
    else:
        print(json.dumps({"jsonrpc": "2.0", "id": m["id"], "error": {"code": -32601, "message": "unknown " + method}}), flush=True)
        continue
    print(json.dumps({"jsonrpc": "2.0", "id": m["id"], "result": r}), flush=True)
