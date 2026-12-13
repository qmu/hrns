"""Evaluation Responses bridge to the existing credential-owning native broker.

No credentials, prompts, summaries or tool decisions are manufactured here.
Only Responses wire clients are supported; Chat conversion is deliberately absent
because it can lose encrypted reasoning across a tool roundtrip.
"""
import copy
import json
from pathlib import Path
import socket
import struct
import time


ALLOWED_FIELDS = {'model','input','instructions','tools','reasoning','store','stream','include',
                  'prompt_cache_key','prompt_cache_options','text','tool_choice','parallel_tool_calls','max_output_tokens'}


def canonical_request(body, model, effort, max_output, reasoning_summary=None, allowed_efforts=()):
    if not isinstance(body,dict) or set(body)-ALLOWED_FIELDS:
        raise ValueError('unsupported Responses request fields')
    items = body.get('input')
    if not isinstance(items,list):
        raise ValueError('explicit input array required; no hidden response-id state')
    if 'prompt_cache_options' in body and body['prompt_cache_options'] != {'mode':'implicit'}:
        raise ValueError('unsupported prompt cache options')
    markers=0
    for item in items:
        if not isinstance(item,dict):continue
        for field in ['content','output']:
            blocks=item.get(field)
            if not isinstance(blocks,list):continue
            for block in blocks:
                if not isinstance(block,dict) or 'prompt_cache_breakpoint' not in block:continue
                if (block['prompt_cache_breakpoint']!={'mode':'explicit'} or block.get('type')!='input_text'
                    or not isinstance(block.get('text'),str)
                    or not (field=='content' and item.get('role')=='user'
                            or field=='output' and item.get('type')=='function_call_output')):
                    raise ValueError('unsupported prompt cache breakpoint')
                markers+=1
    if markers>1 or markers and 'prompt_cache_options' not in body:
        raise ValueError('one prompt cache breakpoint requires implicit options')
    if body.get('model') != model:
        raise ValueError('model differs from frozen upstream')
    if (not isinstance(allowed_efforts,(list,tuple)) or len(allowed_efforts)>8
        or any(not isinstance(e,str) or not e or len(e.encode())>128 or any(c.isspace() or ord(c)<32 for c in e) for e in allowed_efforts)):
        raise ValueError('invalid parent effort allowance')
    incoming=body.get('reasoning')
    selected=incoming.get('effort') if isinstance(incoming,dict) else effort
    if not isinstance(selected,str) or selected not in [effort,*allowed_efforts]:
        raise ValueError('reasoning differs from frozen upstream')
    reasoning = {'effort':selected}
    if reasoning_summary is not None:
        if reasoning_summary != 'auto':
            raise ValueError('unsupported registered reasoning summary')
        reasoning['summary'] = reasoning_summary
    if body.get('reasoning') not in [None, {'effort':selected}, reasoning]:
        raise ValueError('reasoning differs from frozen upstream')
    if body.get('tool_choice') not in [None, 'auto']:
        raise ValueError('unsupported forced tool choice')
    if body.get('text') not in [None, {'verbosity':'low'}]:
        raise ValueError('verbosity differs from frozen upstream')
    if body.get('store',False) is not False or body.get('stream',True) is not True:
        raise ValueError('stateless streaming required')
    if body.get('include') not in [None,['reasoning.encrypted_content']]:
        raise ValueError('unsupported include')
    limit = body.get('max_output_tokens',max_output)
    if type(limit) is not int or not 16 <= limit <= max_output:
        raise ValueError('output bound differs from frozen upstream')
    result = dict(model=model,input=[],reasoning=reasoning,text={'verbosity':'low'},store=False,stream=True,
                  include=['reasoning.encrypted_content'],max_output_tokens=limit)
    if body.get('instructions') is not None:
        if not isinstance(body['instructions'],str):
            raise ValueError('invalid instructions')
        result['input'].append(dict(role='developer',content=body['instructions']))
    for raw in items:
        item = copy.deepcopy(raw)
        if not isinstance(item,dict) or item.get('type','message') not in ['message','reasoning','function_call','function_call_output']:
            raise ValueError('unsupported history item')
        if item.get('type') == 'function_call':
            if item.get('namespace') not in [None,'hrns']:
                raise ValueError('foreign tool namespace')
            item['namespace'] = 'hrns'
        result['input'].append(item)
    tools = body.get('tools',[])
    if not isinstance(tools,list):
        raise ValueError('tool array required')
    functions = []
    for tool in tools:
        if not isinstance(tool,dict):
            raise ValueError('invalid tool definition')
        if tool.get('type') == 'function':
            functions.append(copy.deepcopy(tool))
        elif tool.get('type') == 'namespace' and tool.get('name') == 'hrns':
            nested = tool.get('tools')
            if not isinstance(nested,list) or any(t.get('type') != 'function' for t in nested):
                raise ValueError('only local function tools allowed')
            functions.extend(copy.deepcopy(nested))
        else:
            raise ValueError('hosted or foreign namespace tool rejected')
    if functions:
        result['tools'] = [dict(type='namespace',name='hrns',description='Bounded local coding tools',tools=functions)]
    for key in ['prompt_cache_key','prompt_cache_options','parallel_tool_calls','text']:
        if key in body:
            result[key] = copy.deepcopy(body[key])
    return result


def client_response(response, flat_tools):
    result = copy.deepcopy(response)
    if result.get('status') != 'completed' or not isinstance(result.get('output'),list):
        raise ValueError('complete native response required')
    for item in result['output']:
        if item.get('type') == 'function_call':
            if item.get('namespace') not in [None,'hrns']:
                raise ValueError('foreign output namespace')
            if flat_tools:
                item.pop('namespace',None)
    # Opaque reasoning and all usage details remain byte-for-byte JSON values.
    return result


# Fixed broker categories only; never copy arbitrary provider text.
NATIVE_ERROR_KINDS = frozenset(['policy','auth','budget','usage_limit','provider',
    'transport','timeout','transient','http','context','output_limit','incomplete','unknown'])


class NativeError(RuntimeError):
    def __init__(self, kind):
        self.kind = kind if isinstance(kind,str) and kind in NATIVE_ERROR_KINDS else 'unknown'
        super().__init__('native broker stopped request: '+self.kind)


class NativeSocket:
    def __init__(self, endpoint, timeout=30):
        self.endpoint, self.timeout = str(Path(endpoint)), timeout

    def complete(self, body):
        payload = json.dumps(body,separators=(',',':'),allow_nan=False).encode()
        if len(payload) > 1024*1024:
            raise ValueError('native request size bound')
        deadline = time.monotonic()+self.timeout
        with socket.socket(socket.AF_UNIX) as connection:
            connection.settimeout(self.timeout); connection.connect(self.endpoint)
            connection.sendall(struct.pack('>I',len(payload))+payload)
            def exact(size):
                data = bytearray()
                while len(data) < size:
                    remaining = deadline-time.monotonic()
                    if remaining <= 0:
                        raise TimeoutError('native route deadline; not retried')
                    connection.settimeout(remaining)
                    part = connection.recv(size-len(data))
                    if not part:
                        raise RuntimeError('native response interrupted; not retried')
                    data.extend(part)
                return bytes(data)
            size = struct.unpack('>I',exact(4))[0]
            if size > 1024*1024:
                raise ValueError('native reply size bound')
            response = json.loads(exact(size))
        if response.get('error'):
            raise NativeError(response['error'].get('kind'))
        return response


class ResponseUpstream:
    def __init__(self, transport, model, effort, max_output, flat_tools, reasoning_summary='auto', allowed_efforts=()):
        self.transport,self.model,self.effort,self.max_output=transport,model,effort,max_output
        self.flat_tools,self.reasoning_summary=flat_tools,reasoning_summary
        self.allowed_efforts=allowed_efforts

    def __call__(self,path,body):
        if path!='/v1/responses': raise ValueError('Responses route required')
        canonical=canonical_request(body,self.model,self.effort,self.max_output,self.reasoning_summary,self.allowed_efforts)
        response=self.transport.complete(canonical)
        if response.get('model')!=self.model: raise ValueError('native reported model mismatch')
        from delivery import events
        return 200,'text/event-stream',events(client_response(response,self.flat_tools))
