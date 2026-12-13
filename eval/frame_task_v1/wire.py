"""Supplied-reference four-generation workflow; never a model-quality result."""
import json
from .oracle import BASE

MARKER = 'NATIVE_PORTABLE_CODING_DONE'
WRITES = ['src/decoder.rs', 'src/transport.rs', 'tests/regression.rs']
REGRESSION = '''use frame_repair::run;
#[test] fn split_unicode_and_empty_frame() {
    assert_eq!(run("0002c3|a90000"), "c3a9;");
    assert_eq!(run("0001610002c080"), "ERR");
}
'''


def receipt_text(value):
    if isinstance(value, str):return value
    if isinstance(value, list) and value and all(isinstance(p, dict) and p.get('type')=='text' and isinstance(p.get('text'), str) for p in value):
        return '\n'.join(p['text'] for p in value)
    raise ValueError('invalid tool receipt text')


def blocks(index, body, client, commands, *, writes=None, sources=None, marker=MARKER):
    writes=WRITES if writes is None else writes
    results = []
    for message in body['messages']:
        content = message['content']
        if isinstance(content, str):continue  # Native Messages permits plain user text.
        if not isinstance(content, list):raise ValueError('invalid message content')
        results.extend(block for block in content if isinstance(block, dict) and block.get('type')=='tool_result')
    expected = [] if index == 1 else ['call1'] if index == 2 else ['call1', 'call2', 'call3', 'call4'] if index == 3 else ['call1', 'call2', 'call3', 'call4', 'call5']
    if index not in (1, 2, 3, 4) or sorted(b['tool_use_id'] for b in results) != expected:
        raise ValueError('missing, duplicate or extra tool receipts')
    by_id = {b['tool_use_id']: b for b in results}
    if any(b.get('is_error') for b in results):
        raise ValueError('failed native tool receipt')
    if index >= 2 and 'Repair this repository' not in receipt_text(by_id['call1']['content']):
        raise ValueError('specification receipt missing')
    if index >= 3:
        for identifier, path in zip(['call2', 'call3', 'call4'], writes):
            if path not in receipt_text(by_id[identifier]['content']):
                raise ValueError('write receipt path missing')
    if index == 4:
        from run_coding_comparison_v1 import observed_tests
        if len(commands) != 1 or observed_tests(commands) != [5]:
            raise ValueError('successful five-test command receipt missing')
        if '4 passed; 0 failed' not in receipt_text(by_id['call5']['content']) or '1 passed; 0 failed' not in receipt_text(by_id['call5']['content']):
            raise ValueError('native test output missing')
    if index == 1:
        return [dict(type='tool_use', id='call1', name='read', input=dict(path='README.md'))]
    if index == 2:
        sources = sources if sources is not None else [(BASE / 'reference/decoder.rs').read_text(), (BASE / 'reference/transport.rs').read_text(), REGRESSION]
        return [dict(type='tool_use', id=f'call{i + 2}', name='write', input=dict(path=path, content=source))
                for i, (path, source) in enumerate(zip(writes, sources))]
    if index == 3:
        name, args = 'exec', dict(argv=['cargo', 'test', '--offline'])
        if client in ('pi', 'opencode'):
            name, args = ('bash' if client == 'pi' else 'shell'), dict(command='cargo test --offline')
        return [dict(type='tool_use', id='call5', name=name, input=args)]
    return [dict(type='tool_use', id='call6', name='plan', input=dict(finish=marker))] if client == 'hrns' else [dict(type='text', text=marker)]


def claude_stream(model, contents, *, cached=False):
    rows=[dict(type='message_start', message=dict(id='msg_frame_fixture', type='message', role='assistant', model=model,
        content=[], stop_reason=None, stop_sequence=None, usage=dict(input_tokens=1 if cached else 20, output_tokens=0,
        cache_read_input_tokens=3 if cached else 0, cache_creation_input_tokens=5 if cached else 0)))]
    for index, block in enumerate(contents):
        tool=block['type']=='tool_use'
        initial=dict(block,input={}) if tool else dict(type='text',text='')
        delta=dict(type='input_json_delta',partial_json=json.dumps(block['input'])) if tool else dict(type='text_delta',text=block['text'])
        rows.extend([dict(type='content_block_start',index=index,content_block=initial),
            dict(type='content_block_delta',index=index,delta=delta),dict(type='content_block_stop',index=index)])
    rows.extend([dict(type='message_delta',delta=dict(stop_reason='tool_use' if any(b['type']=='tool_use' for b in contents) else 'end_turn',stop_sequence=None),usage=dict(output_tokens=2 if cached else 5)),dict(type='message_stop')])
    return ''.join('event: '+r['type']+'\ndata: '+json.dumps(r)+'\n\n' for r in rows).encode()
