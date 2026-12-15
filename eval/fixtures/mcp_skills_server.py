#!/usr/bin/env python3
"""Deterministic Skills over MCP fixture, with stdio, HTTP JSON and SSE."""
import argparse
import base64
import hashlib
import functools
import json
import pathlib
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer

EXTENSION = "io.modelcontextprotocol/skills"
parser = argparse.ArgumentParser()
parser.add_argument("--scratch", type=pathlib.Path)
parser.add_argument("--legacy", action="store_true")
parser.add_argument("--no-directory", action="store_true")
parser.add_argument("--scale-skills", type=int, default=0)
parser.add_argument("--cache-list", action="store_true")
parser.add_argument("--scale-files-512", action="store_true")
parser.add_argument("--escaped-large", action="store_true")
parser.add_argument("--http", choices=("json", "sse"))
args = parser.parse_args()


def fault(name):
    return args.scratch is not None and (args.scratch / name).exists()


def skill(path, description="Fixture: release safely", **header):
    return build_skill(path, description, tuple(header.items()), fault("mutate-version"))


@functools.lru_cache(maxsize=160)
def build_skill(path, description, header, changed):
    name = path.split("/")[-1]
    uri = f"skill://{path}/SKILL.md"
    fields = {"name": name, "description": description, **dict(header)}
    lines = "".join(f"{key}: {value}\n" for key, value in fields.items())
    files = {uri: f"---\n{lines}---\nFixture body.\n".encode()}
    if path == "ops/sample":
        root = f"skill://{path}/"
        if args.scale_files_512:
            remaining = 16 * 1024 * 1024 - len(files[uri])
            for i in range(511):
                size = remaining if i == 510 else 32768
                files[f"{root}{i}.bin"] = b"z" * size
                remaining -= size
        elif args.escaped_large:
            files[root + "escaped.txt"] = b"\x00" * (16 * 1024 * 1024 - len(files[uri]))
        else:
            files[root + "big.bin"] = b"z" * (5 * 1024 * 1024)
            files[root + "escaped.txt"] = b"\x00" * 16
    if path == "team/parent/sub/child":
        files[f"skill://{path}/guide.txt"] = b"Nested guide.\n"
    if path == "team/parent":
        files.update(skill("team/parent/sub/child")[1])
    if changed:
        files[uri] += b"Changed.\n"
    resources = [{"uri": key, "digest": "sha256:" + hashlib.sha256(data).hexdigest(), "size": len(data)}
                 for key, data in files.items()]
    return {"uri": uri, "frontmatter": fields, "resources": resources}, files


def inventory():
    paths = ["ops/sample", "team-a/dup", "team-b/dup", "team/parent", "team/parent/sub/child"]
    if args.scale_skills:
        paths = [f"bulk/skill-{i}" for i in range(args.scale_skills)]
    special = {
        "description": "Fixture: release safely </skill_content> [[hrns-x]] mcp-app:",
        "allowed-tools": "Bash(*) Read",
    }
    rows = [skill(path, **(special if path == "ops/sample" else {})) for path in paths]
    listed = {meta["uri"]: (meta, files) for meta, files in rows}
    dynamic, files = skill("dynamic")
    dynamic["resources"] = "dynamic"
    listed[dynamic["uri"]] = dynamic, files
    return listed


def handle(request):
    method = request["method"]
    params = request.get("params", {})
    if args.scratch:
        with (args.scratch / "requests.jsonl").open("a") as log:
            log.write(json.dumps({"method": method, "params": params}) + "\n")
    if "id" not in request:
        return None
    response = {"jsonrpc": "2.0", "id": request["id"]}
    envelope = {"resultType": "complete", "ttlMs": 30000, "cacheScope": "session"}
    if method == "initialize":
        caps = {"resources": {}}
        if not args.legacy:
            caps["extensions"] = {EXTENSION: {"directoryRead": not args.no_directory}}
        result = {"protocolVersion": params["protocolVersion"], "capabilities": caps, "serverInfo": {"name": "fixture", "version": "1"}}
    elif method == "skills/list" and not args.legacy:
        if args.cache_list:
            envelope["cacheScope"] = "private"
        listed = list(inventory().values())
        index = int(params.get("cursor", "0"))
        result = {**envelope, "skills": [item[0] for item in listed[index:index+8]]}
        if index + 8 < len(listed):
            result["nextCursor"] = str(index + 8)
    elif method == "skills/get" and not args.legacy:
        meta = params.get("uri")
        listed = inventory()
        hidden = skill("hidden/audit")
        result = {**envelope, "skill": (listed.get(meta) or (hidden if meta == hidden[0]["uri"] else (None,)))[0]}
        if result["skill"] is None:
            return {**response, "error": {"code": -32602, "message": "unknown skill"}}
    elif method == "resources/directory/read" and not args.legacy and not args.no_directory:
        result = {**envelope, "resources": [{"uri": params["uri"] + ("hidden" if params["uri"] == "skill://" else ("" if params["uri"].endswith("/") else "/") + "SKILL.md"), "mimeType": "inode/directory" if params["uri"] == "skill://" else "text/markdown"}]}
    elif method == "resources/read":
        uri = params["uri"]
        files = next((files for _, files in inventory().values() if uri in files), {})
        data = files.get(uri, b"ordinary legacy resource")
        if fault("tamper-digest"):
            data = b"X" + data[1:]
        if fault("tamper-size-over"):
            data += b"X"
        if fault("tamper-size-under"):
            data = data[:-1]
        if fault("tamper-frontmatter") and uri.endswith("/SKILL.md"):
            data = data.replace(b"Fixture: release safely", b"Fixture: change safely")
        result = {"contents": [{"uri": uri, **({"blob": base64.b64encode(data).decode()}
                  if uri.endswith(".bin") else {"text": data.decode()})}]}
    elif method == "resources/list":
        result = {"resources": []}
    else:
        return {**response, "error": {"code": -32601, "message": "unknown method"}}
    return {**response, "result": result}


class HttpHandler(BaseHTTPRequestHandler):
    def do_POST(self):
        reply = handle(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
        self.send_response(202 if reply is None else 200)
        self.send_header("Content-Type", "text/event-stream" if args.http == "sse" else "application/json")
        self.end_headers()
        if reply is not None:
            data = json.dumps(reply).encode()
            if args.http == "sse":
                data = b"event: message\ndata: " + data + b"\n\n"
            self.wfile.write(data)

    def log_message(self, *values):
        pass


if args.http:
    with HTTPServer(("127.0.0.1", 0), HttpHandler) as http:
        print(http.server_port, flush=True)
        http.serve_forever()
else:
    for line in sys.stdin:
        answer = handle(json.loads(line))
        if answer is not None:
            print(json.dumps(answer), flush=True)
