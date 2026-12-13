"""Explicit pass-through profiles for independently constrained native clients."""
from auth import AuthError

OPENCODE_PROFILE = "opencode-mcp-v2"
OPENCODE_NATIVE_PROFILE = "opencode-native-v1"
CODEX_NATIVE_PROFILE = "codex-native-v1"
MCP_NAMES = {"hrns_eval_" + name for name in ("read", "list", "search", "write", "edit", "exec", "result_read")}
# Captured from the pinned 2.1.1 native build agent, not inferred from client input.
NATIVE_NAMES = {"glob", "grep", "patch", "read", "shell", "skill", "subagent", "webfetch", "websearch", "execute"}
# Captured from the pinned Codex 0.163.0 `codex exec` client with the shell tool enabled and the
# standard-responses compatibility catalog; not inferred from client input.
CODEX_FUNCTION_NAMES = {"exec_command", "write_stdin", "request_user_input", "request_user_input_async"}
CODEX_CUSTOM_NAMES = {"apply_patch"}
CODEX_NAMESPACES = {"clock", "multi_agent_v1"}


# Fixed codes only. Never reflect unknown exception text or request values into
# diagnostics, even when a malformed field contains a credential or source text.
_POLICY_CODES = {
    "unsupported native request fields": "native_fields",
    "native model or reasoning differs from policy": "native_model_reasoning",
    "native request must use explicit stateless streaming": "native_stateless_streaming",
    "invalid native instructions": "native_instructions",
    "invalid native cache key": "native_cache_key",
    "unsupported native text setting": "native_text",
    "unsupported native tool selection": "native_tool_selection",
    "invalid native parallel tool setting": "native_parallel_tools",
    "native request requires explicit history and tool arrays": "native_history_arrays",
    "native profile allows only named common MCP functions": "native_tool_definitions",
    "native profile rejects embedded tools or unsupported history items": "native_history_items",
    "native history contains an unsupported function call": "native_history_function",
    "invalid native client metadata": "native_client_metadata",
}


def policy_rejection_code(error, request):
    code = _POLICY_CODES.get(str(error), "request_policy") if isinstance(error, AuthError) else "request_policy"
    if code == "native_tool_selection" and isinstance(request, dict) and request.get("tool_choice") == "none":
        return "native_tool_choice_none"
    return code


def validate_message_only_event(event):
    """Do not relay a provider tool call when the client explicitly disabled tools."""
    if not isinstance(event, dict):
        raise AuthError('provider violated message-only tool selection')
    kind = event.get('type', '')
    if not isinstance(kind, str) or kind.startswith(('response.function_call_', 'response.custom_tool_call_')):
        raise AuthError('provider violated message-only tool selection')
    items = []
    if 'item' in event:
        items.append(event['item'])
    response = event.get('response')
    if isinstance(response, dict):
        output = response.get('output', [])
        if not isinstance(output, list):
            raise AuthError('provider violated message-only tool selection')
        items.extend(output)
    if any(not isinstance(item, dict) or item.get('type') not in ('message', 'reasoning') for item in items):
        raise AuthError('provider violated message-only tool selection')


def validate_opencode(body, model, effort):
    _validate_opencode(body,model,effort,MCP_NAMES)


def validate_native_opencode(body, model, effort):
    _validate_opencode(body,model,effort,NATIVE_NAMES)


def _validate_opencode(body, model, effort, permitted_names):
    allowed = {"model", "input", "tools", "reasoning", "store", "stream", "include",
               "instructions", "prompt_cache_key", "text", "tool_choice", "parallel_tool_calls"}
    if not isinstance(body, dict) or set(body) - allowed:
        raise AuthError("unsupported native request fields")
    if body.get("model") != model or body.get("reasoning") != {"effort": effort}:
        raise AuthError("native model or reasoning differs from policy")
    if (body.get("store") is not False or body.get("stream") is not True
            or body.get("include") != ["reasoning.encrypted_content"]):
        raise AuthError("native request must use explicit stateless streaming")
    if "instructions" in body and not isinstance(body["instructions"], str):
        raise AuthError("invalid native instructions")
    if "prompt_cache_key" in body and (not isinstance(body["prompt_cache_key"], str)
                                       or len(body["prompt_cache_key"]) > 128):
        raise AuthError("invalid native cache key")
    if "text" in body and body["text"] != {"verbosity": "low"}:
        raise AuthError("unsupported native text setting")
    if "tool_choice" in body and body["tool_choice"] not in ("auto", "none"):
        raise AuthError("unsupported native tool selection")
    if "parallel_tool_calls" in body and type(body["parallel_tool_calls"]) is not bool:
        raise AuthError("invalid native parallel tool setting")
    history, tools = body.get("input"), body.get("tools", [])
    if not isinstance(history, list) or not isinstance(tools, list):
        raise AuthError("native request requires explicit history and tool arrays")
    names = set()
    for tool in tools:
        if (not isinstance(tool, dict) or set(tool) - {"type", "name", "description", "parameters", "strict"}
                or tool.get("type") != "function" or not isinstance(tool.get("name"), str)
                or tool["name"] not in permitted_names or tool["name"] in names
                or not isinstance(tool.get("parameters"), dict)):
            raise AuthError("native profile allows only named common MCP functions")
        names.add(tool["name"])
    for item in history:
        if (not isinstance(item, dict) or "tools" in item or item.get("type", "message") not in
                ("message", "reasoning", "function_call", "function_call_output")):
            raise AuthError("native profile rejects embedded tools or unsupported history items")
        if item.get("type") == "function_call" and (not isinstance(item.get("name"), str)
                or item["name"] not in permitted_names or item.get("namespace") is not None):
            raise AuthError("native history contains an unsupported function call")


def validate_native_codex(body, model, effort):
    """Pass-through profile for the pinned Codex exec client: its own tool names, nothing hosted."""
    allowed = {"model", "input", "tools", "reasoning", "store", "stream", "include", "instructions",
               "prompt_cache_key", "text", "tool_choice", "parallel_tool_calls", "client_metadata"}
    if not isinstance(body, dict) or set(body) - allowed:
        raise AuthError("unsupported native request fields")
    if body.get("model") != model or body.get("reasoning") != {"effort": effort}:
        raise AuthError("native model or reasoning differs from policy")
    if (body.get("store") is not False or body.get("stream") is not True
            or body.get("include") != ["reasoning.encrypted_content"]):
        raise AuthError("native request must use explicit stateless streaming")
    if "instructions" in body and not isinstance(body["instructions"], str):
        raise AuthError("invalid native instructions")
    if "prompt_cache_key" in body and (not isinstance(body["prompt_cache_key"], str)
                                       or len(body["prompt_cache_key"]) > 128):
        raise AuthError("invalid native cache key")
    if "text" in body and body["text"] != {"verbosity": "low"}:
        raise AuthError("unsupported native text setting")
    if "tool_choice" in body and body["tool_choice"] not in ("auto", "none"):
        raise AuthError("unsupported native tool selection")
    if "parallel_tool_calls" in body and type(body["parallel_tool_calls"]) is not bool:
        raise AuthError("invalid native parallel tool setting")
    metadata = body.get("client_metadata", {})
    if (not isinstance(metadata, dict) or len(metadata) > 32
            or any(not isinstance(key, str) or len(key) > 64 or not isinstance(value, (str, int, bool))
                   or isinstance(value, str) and len(value) > 2048 for key, value in metadata.items())):
        raise AuthError("invalid native client metadata")
    history, tools = body.get("input"), body.get("tools", [])
    if not isinstance(history, list) or not isinstance(tools, list):
        raise AuthError("native request requires explicit history and tool arrays")
    names = set()
    for tool in tools:
        if not isinstance(tool, dict) or not isinstance(tool.get("name"), str) or tool["name"] in names:
            raise AuthError("native profile allows only named common MCP functions")
        kind = tool.get("type")
        if kind == "function":
            valid = (not set(tool) - {"type", "name", "description", "parameters", "strict"}
                     and tool["name"] in CODEX_FUNCTION_NAMES and isinstance(tool.get("parameters"), dict))
        elif kind == "custom":
            valid = (not set(tool) - {"type", "name", "description", "format"}
                     and tool["name"] in CODEX_CUSTOM_NAMES)
        elif kind == "namespace":
            valid = (not set(tool) - {"type", "name", "description", "tools"}
                     and tool["name"] in CODEX_NAMESPACES and isinstance(tool.get("tools"), list)
                     and all(isinstance(entry, dict) and entry.get("type") == "function"
                             and isinstance(entry.get("name"), str) and 1 <= len(entry["name"]) <= 64
                             and not set(entry) - {"type", "name", "description", "parameters", "strict"}
                             for entry in tool["tools"]))
        else:
            valid = False
        if not valid:
            raise AuthError("native profile allows only named common MCP functions")
        names.add(tool["name"])
    for item in history:
        if (not isinstance(item, dict) or "tools" in item or item.get("type", "message") not in
                ("message", "reasoning", "function_call", "function_call_output",
                 "custom_tool_call", "custom_tool_call_output")):
            raise AuthError("native profile rejects embedded tools or unsupported history items")
        if item.get("type") == "function_call":
            namespace = item.get("namespace")
            if (not isinstance(item.get("name"), str)
                    or (namespace is None and item["name"] not in CODEX_FUNCTION_NAMES)
                    or (namespace is not None and namespace not in CODEX_NAMESPACES)):
                raise AuthError("native history contains an unsupported function call")
        if item.get("type") == "custom_tool_call" and item.get("name") not in CODEX_CUSTOM_NAMES:
            raise AuthError("native history contains an unsupported function call")
