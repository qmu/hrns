"""Capture native client request shapes against a non-inferencing local endpoint."""
import argparse
from contextlib import nullcontext
import hashlib
import json
import os
from pathlib import Path
import secrets
import sys
import tempfile
import threading

sys.path.insert(0, str(Path(__file__).resolve().parent / "legacy_control"))
from http_gateway import GatewayServer
from native_client_config import environment_for
from baseline_probe import capture, setup
from codex_mcp_probe import command_for
from opencode_server import private_server
from codex_catalog import prepare as prepare_codex_catalog


def configure(agent, binary, model, root, environment, url, command=None, catalog=None, disable_code_mode=False):
    command = command if command is not None else setup(agent, binary, model, root)
    if agent == "opencode":
        path = root / "opencode.json"
        config = json.loads(path.read_text())
        config["providers"]["openai"]["settings"] = {"baseURL": url}
        path.write_text(json.dumps(config))
        environment["OPENAI_API_KEY"] = environment["HRNS_GATEWAY_TOKEN"]
    else:
        settings = {"model_provider": "hrns_gateway", "model_providers.hrns_gateway.name": "hrns evaluation",
                    "model_providers.hrns_gateway.base_url": url,
                    "model_providers.hrns_gateway.env_key": "HRNS_GATEWAY_TOKEN",
                    "model_providers.hrns_gateway.wire_api": "responses",
                    "model_providers.hrns_gateway.requires_openai_auth": False,
                    "model_providers.hrns_gateway.request_max_retries": 0,
                    "model_providers.hrns_gateway.stream_max_retries": 0,
                    "model_providers.hrns_gateway.supports_websockets": False}
        for key, value in settings.items():
            command[-1:-1] = ["-c", key + "=" + json.dumps(value)]
        if catalog is not None:
            command[-1:-1] = ["-c", "model_catalog_json=" + json.dumps(str(catalog))]
        if disable_code_mode:
            for name in ("code_mode", "code_mode_host", "code_mode_only", "code_mode_only_strict_3p_tools"):
                command[-1:-1] = ["-c", f"features.{name}=false"]
    return command




def enable_mcp(agent, binary, tool_binary, model, root, directory):
    if agent == "codex":
        return command_for(binary, tool_binary, root, directory, model)
    command = setup(agent, binary, model, root)
    config = json.loads((root / "opencode.json").read_text())
    config["agents"]["hrns_probe"]["steps"] = 3
    config["agents"]["hrns_probe"]["permissions"].append({
        "action": "hrns_eval_read", "resource": "*", "effect": "allow"})
    config["mcp"] = {"servers": {"hrns_eval": {"type": "local", "codemode": False,
        "command": [str(tool_binary), "mcp", "--root", str(root), "--read-only",
                    "--audit-log", str(directory / "mcp-audit.jsonl")]}}}
    (root / "opencode.json").write_text(json.dumps(config))
    return command


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--agent", choices=["codex", "opencode"], required=True)
    parser.add_argument("--binary", type=Path, required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--tool-binary", type=Path, help="also register the shared read-only MCP tool runner")
    parser.add_argument("--codex-catalog-compat", action="store_true", help="explicitly test standard Responses catalog compatibility")
    parser.add_argument("--codex-no-code-mode", action="store_true", help="diagnostic only: disable Codex code-mode features without rewriting requests")
    args = parser.parse_args()
    if args.codex_catalog_compat and args.agent != "codex":
        parser.error("catalog compatibility applies only to Codex")
    if args.codex_no_code_mode and args.agent != "codex":
        parser.error("code-mode diagnostics apply only to Codex")
    directory = Path(tempfile.mkdtemp(prefix="hrns-gateway-capture-", dir="/tmp")).resolve()
    root = directory / "workspace"
    root.mkdir(mode=0o700)
    token = secrets.token_hex(32)
    environment = environment_for(directory, token)
    observations = []
    def processor(request):
        if len(observations) < 8:
            name = directory / f"request-{len(observations)}.json"
            descriptor = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(descriptor, "w") as stream:
                json.dump(request, stream)
            additional = [item for item in request.get("input", []) if isinstance(item, dict)
                          and item.get("type") == "additional_tools"]
            observations.append({"keys": sorted(request), "model": request.get("model"),
                                 "stream": request.get("stream"), "tool_types": [
                                     item.get("type") for item in request.get("tools", []) if isinstance(item, dict)],
                                 "top_level_tool_names": [item.get("name") for item in request.get("tools", []) if isinstance(item, dict)],
                                 "additional_tool_groups": [{"name": group.get("name"),
                                      "tools": [{"type": tool.get("type"), "name": tool.get("name")}
                                                for tool in group.get("tools", []) if isinstance(tool, dict)]}
                                     for item in additional for group in item.get("tools", []) if isinstance(group, dict)]})
        return 400, {"error": {"type": "invalid_request_error", "message": "capture only; no inference"}}, "application/json"
    server = GatewayServer(processor, token)
    thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": .1}, daemon=True)
    thread.start()
    result = None
    catalog_receipt = None
    try:
        url = f"http://127.0.0.1:{server.server_port}/v1"
        binary = args.binary.resolve(strict=True)
        catalog, catalog_receipt = prepare_codex_catalog(binary, args.model, root, environment, directory) if args.codex_catalog_compat else (None, None)
        command = enable_mcp(args.agent, binary, args.tool_binary.resolve(strict=True), args.model, root, directory) if args.tool_binary else None
        command = configure(args.agent, binary, args.model, root, environment, url, command, catalog=catalog,
                            disable_code_mode=args.codex_no_code_mode)
        context = private_server(binary, root, environment, directory) if args.tool_binary and args.agent == "opencode" else nullcontext((None, environment))
        with context as (native_server, environment):
            if native_server:
                index = command.index("--standalone")
                command[index:index+1] = ["--server", native_server]
            result = capture(command, root, environment, 45)
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)
    report = {"kind": "native_gateway_request_capture_only", "agent": args.agent,
              "provider_credentials_injected": False, "gateway_upstream_inference_performed": False,
              "operating_system_isolation": False, "independent_egress_audit": False,
              "shared_mcp_registered": args.tool_binary is not None,
              "catalog_compatibility": catalog_receipt,
              "code_mode_features_disabled": args.codex_no_code_mode,
              "captured_requests": observations, "exit_code": result.returncode if result else None}
    with binary.open("rb") as stream:
        report["binary_sha256"] = hashlib.file_digest(stream, "sha256").hexdigest()
    for name, body in [("report.json", json.dumps(report).encode()),
                       ("stdout.jsonl", result.stdout), ("stderr.txt", result.stderr)]:
        descriptor = os.open(directory / name, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(body)
    print(json.dumps(report))
    print("Protected capture directory: " + str(directory))
    return 0 if observations else 1


if __name__ == "__main__":
    raise SystemExit(main())
