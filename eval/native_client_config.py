"""Evaluation client configuration only; no tool, authentication or provider service."""
import json
import os
from private_records import PrivateRecords

MCP_NAMES={"hrns_eval_"+name for name in ("read","list","search","write","edit","exec","result_read")}

class NativeGatewayRecords(PrivateRecords):
    """Evaluator view of native root rendezvous and nested inference receipts."""
    def __init__(self,directory):
        super().__init__(directory)
        self.inference=PrivateRecords(self.directory/'inference')
    def load(self,name):
        if name in ('budget.json','last-policy-rejection.json'):return self.inference.load(name)
        return super().load(name)

def native_executor_cleanup(binary,root,policy,image):
    """Ask native startup to reconcile owned intents; never issue an exec request."""
    from native_mcp_client import NativeMcpClient
    from receipt_io import read_receipt
    record=root/'.hrns/native-executor.record'
    if not os.path.lexists(record):return dict(cleanup_confirmed=True,status='no_command_intent')
    client=NativeMcpClient(binary,root,config=policy,exec_image=image,timeout=45)
    try:
        receipt=read_receipt(record)
        return dict(cleanup_confirmed=receipt.get('status')=='removed',status=receipt.get('status'),
                    recovery=receipt.get('last_recovery'))
    finally:client.close()


def environment_for(directory, token):
    environment = {key: os.environ[key] for key in ("PATH", "LANG", "LC_ALL") if key in os.environ}
    for key, name in [("HOME", "home"), ("CODEX_HOME", "codex"), ("XDG_CONFIG_HOME", "config"),
                      ("XDG_DATA_HOME", "data"), ("XDG_STATE_HOME", "state"), ("XDG_CACHE_HOME", "cache")]:
        path = directory / name
        path.mkdir(mode=0o700)
        environment[key] = str(path)
    environment["HRNS_GATEWAY_TOKEN"] = token
    return environment



def setup(binary, tool_binary, root, directory, environment, url, policy, model, requests, tool_plugin=None, *, native_mcp=True, exec_image=None):
    config = {
        "agents": {"build": {"steps": requests, "permissions": [
            {"action": "*", "resource": "*", "effect": "deny"},
            *({"action": name, "resource": "*", "effect": "allow"} for name in sorted(MCP_NAMES))]}},
        "providers": {"openai": {"settings": {"baseURL": url}, "models": {model: {
            "variants": [{"id": "hrns_low", "settings": {"reasoningEffort": "low"}}]}}}},
        "mcp": {"servers": {"hrns_eval": {"type": "local", "codemode": False,
            "command": [str(tool_binary),"mcp","--root",str(root),"--config",str(policy),
                        "--allow-exec","--audit-log",str(directory/"mcp-audit.jsonl")]}}},
    }
    if not native_mcp:
        raise ValueError("Python MCP is retired; use native tools or the original historical Git revision")
    if not environment.get("TMPDIR"):
        temporary=directory/"mcp-client-tmp"
        temporary.mkdir(mode=0o700,exist_ok=True)
        environment["TMPDIR"]=str(temporary.resolve())
    if tool_plugin:
        config["mcp"]["servers"]["hrns_eval"]["command"] += ["--tool-plugin", str(tool_plugin)]
    if exec_image:
        config["mcp"]["servers"]["hrns_eval"]["command"] += ["--exec-image", exec_image]
    # No mutable project config owns permissions, commands or provider routing.
    environment["OPENCODE_CONFIG_CONTENT"] = json.dumps(config)
    environment["OPENCODE_CONFIG_PROJECT_DISABLE"] = "true"
    environment["OPENCODE_DISABLE_PROJECT_CONFIG"] = "true"
    environment["OPENAI_API_KEY"] = environment["HRNS_GATEWAY_TOKEN"]
    return [str(binary), "run", "--agent", "build", "--title", "hrns-public-development",
            "--model", f"openai/{model}#hrns_low", "--format", "json",
            "Read README.md and repair the implementation. Keep the documented API. "
            "Verify with local tests before finishing."], config

