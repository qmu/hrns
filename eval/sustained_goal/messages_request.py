"""Offline admission preflight for a narrow native Messages local-tool track.

Returns the ORIGINAL bytes, including opaque signatures. No transport, credentials,
token-bound proof or paid admission is provided by this module.
"""
import math
from messages_usage import decode

LIMIT = 1024 * 1024
FIELDS = {'model', 'max_tokens', 'messages', 'system', 'tools', 'tool_choice',
          'stream', 'thinking', 'metadata', 'temperature', 'top_p', 'top_k',
          'stop_sequences', 'service_tier'}


def require(condition):
    if not condition:
        raise ValueError('unregistered native Messages request')


def validate_messages_request(path, payload, *, model, max_output, tool_names,
                              profile='local-tools-v1', effort=None):
    """Check explicit scope without normalizing JSON or inventing token bounds.

    This restricted text/local-tool profile deliberately excludes media, hosted
    tools, containers, server-side state, automatic compaction and unknown fields.
    A live controller still needs a preregistered input-token bound and ledger.
    """
    require(profile in ('local-tools-v1', 'claude-code-2.1.322-v1'))
    pinned_client = profile == 'claude-code-2.1.322-v1'
    require((pinned_client and isinstance(effort, str) and effort in ('low', 'medium', 'high', 'xhigh', 'max'))
            or (not pinned_client and effort is None))
    require(path in ('/v1/messages', '/v1/messages?beta=true'))
    require(type(payload) is bytes and 0 < len(payload) <= LIMIT)
    require(isinstance(model, str) and bool(model))
    require(type(max_output) is int and 1 <= max_output <= (1 << 31)-1)
    require(isinstance(tool_names, (list, tuple)) and len(tool_names) <= 128
            and all(isinstance(n, str) and 0 < len(n) <= 128 for n in tool_names)
            and len(set(tool_names)) == len(tool_names))
    body = decode(payload.decode('utf-8'))
    fields = FIELDS | ({'output_config', 'context_management'} if pinned_client else set())
    require(isinstance(body, dict) and not set(body)-fields)
    require(body.get('model') == model and body.get('stream') is True)
    output = body.get('max_tokens')
    require(type(output) is int and 1 <= output <= max_output)
    require(body.get('service_tier', 'standard') == 'standard')
    if pinned_client:
        # Parent-selected exact settings; history cannot raise or lower effort.
        require(body.get('output_config') == {'effort': effort})
        require(body.get('thinking') == {'type': 'adaptive', 'display': 'updates'})
        require(body.get('context_management') == {
            'edits': [{'type': 'clear_thinking_20251015', 'keep': 'all'}]})
    # Parsed JSON can overflow a finite exponent without using NaN/Infinity.
    def finite(value):
        if isinstance(value, float): require(math.isfinite(value))
        elif isinstance(value, dict):
            for child in value.values(): finite(child)
        elif isinstance(value, list):
            for child in value: finite(child)
    finite(body)
    markers = []
    def cache(block):
        if 'cache_control' in block:
            value = block['cache_control']
            require(isinstance(value, dict) and not set(value)-{'type', 'ttl'}
                    and value.get('type') == 'ephemeral'
                    and value.get('ttl', '5m') in ('5m', '1h'))
            markers.append(value.get('ttl', '5m'))
    def text(block):
        require(isinstance(block, dict) and not set(block)-{'type', 'text', 'cache_control'}
                and block.get('type') == 'text' and isinstance(block.get('text'), str))
        cache(block)
    system = body.get('system', '')
    require(isinstance(system, (str, list)))
    tools = body.get('tools', [])
    require(isinstance(tools, list) and len(tools) <= len(tool_names))
    names = set()
    for tool in tools:
        require(isinstance(tool, dict) and not set(tool)-{
            'name', 'description', 'input_schema', 'cache_control', 'type'})
        name = tool.get('name')
        require(isinstance(name, str) and name in tool_names and name not in names
                and tool.get('type', 'custom') == 'custom'
                and isinstance(tool.get('description', ''), str)
                and isinstance(tool.get('input_schema'), dict)
                and tool['input_schema'].get('type') == 'object')
        names.add(name); cache(tool)
    if isinstance(system, list):
        for block in system: text(block)
    choice = body.get('tool_choice', {'type': 'auto'})
    require(isinstance(choice, dict) and not set(choice)-{'type', 'name', 'disable_parallel_tool_use'})
    require(choice.get('type') in ('auto', 'any', 'none', 'tool'))
    require('disable_parallel_tool_use' not in choice or type(choice['disable_parallel_tool_use']) is bool)
    require((choice.get('type') == 'tool' and isinstance(choice.get('name'), str) and choice['name'] in names)
            or (choice.get('type') != 'tool' and 'name' not in choice))
    thinking = body.get('thinking', {'type': 'disabled'})
    require(pinned_client or isinstance(thinking, dict) and (thinking == {'type': 'disabled'} or
            set(thinking) == {'type', 'budget_tokens'} and thinking['type'] == 'enabled'
            and type(thinking['budget_tokens']) is int and 1024 <= thinking['budget_tokens'] < output))
    for key, low, high in [('temperature', 0, 1), ('top_p', 0, 1), ('top_k', 0, (1 << 31)-1)]:
        if key in body:
            value = body[key]
            require(type(value) in (int, float) and low <= value <= high)
            if key == 'top_k': require(type(value) is int)
    if 'metadata' in body:
        require(isinstance(body['metadata'], dict) and set(body['metadata']) <= {'user_id'}
                and ('user_id' not in body['metadata'] or isinstance(body['metadata']['user_id'], str)))
    if 'stop_sequences' in body:
        require(isinstance(body['stop_sequences'], list)
                and all(isinstance(s, str) for s in body['stop_sequences']))
    messages = body.get('messages')
    require(isinstance(messages, list) and 0 < len(messages) <= 4096)
    calls = {}; results = set()
    for message in messages:
        if pinned_client and isinstance(message, dict) and message.get('role') == 'system':
            require(set(message) == {'role', 'content', 'output_config'}
                    and message['content'] == [] and message['output_config'] == {'effort': effort})
            continue
        require(isinstance(message, dict) and set(message) == {'role', 'content'}
                and message['role'] in ('user', 'assistant'))
        content = message['content']
        require(isinstance(content, (str, list)))
        if isinstance(content, str): continue
        for block in content:
            require(isinstance(block, dict))
            kind = block.get('type')
            if kind == 'text': text(block)
            elif kind == 'thinking':
                require(message['role'] == 'assistant' and set(block) == {'type', 'thinking', 'signature'}
                        and isinstance(block['thinking'], str) and isinstance(block['signature'], str)
                        and bool(block['signature']))
            elif kind == 'redacted_thinking':
                require(message['role'] == 'assistant' and set(block) == {'type', 'data'}
                        and isinstance(block['data'], str) and bool(block['data']))
            elif kind == 'tool_use':
                require(message['role'] == 'assistant' and not set(block)-{'type', 'id', 'name', 'input', 'cache_control'}
                        and isinstance(block.get('id'), str) and bool(block['id']) and block['id'] not in calls
                        and isinstance(block.get('name'), str) and block['name'] in names and isinstance(block.get('input'), dict))
                calls[block['id']] = block['name']; cache(block)
            elif kind == 'tool_result':
                require(message['role'] == 'user' and not set(block)-{'type', 'tool_use_id', 'content', 'is_error', 'cache_control'}
                        and isinstance(block.get('tool_use_id'), str) and block['tool_use_id'] in calls
                        and block['tool_use_id'] not in results
                        and ('is_error' not in block or type(block['is_error']) is bool))
                result = block.get('content', '')
                require(isinstance(result, (str, list)))
                if isinstance(result, list):
                    for child in result: text(child)
                results.add(block['tool_use_id']); cache(block)
            else: require(False)
    require(len(markers) <= 4)
    # Longer-lived prefixes must precede shorter-lived breakpoints.
    require(not any(markers[i] == '5m' and '1h' in markers[i+1:] for i in range(len(markers))))
    return payload
